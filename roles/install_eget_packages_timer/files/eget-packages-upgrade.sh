#!/usr/bin/env bash
# Managed by Ansible (ansible-my): roles/install_eget_packages_timer
#
# Updates every package that eget manages on this host. Runs as root, because
# some packages live in root's directories (dnscrypt-proxy in /usr/sbin), but
# on EGET_USER's eget state, which is given back to that user at the end.
#
# `eget update --all` alone is not enough:
#   - it exits 0 when it could not check packages (bad token, rate limit, no
#     network) and only prints "check_failed <name> (<repo>): <error>";
#   - it never updates packages installed from a plain URL (rclone, ufw-docker):
#     they have no release tag, so their check always fails. They are
#     downloaded again here.
#
# Environment: EGET_USER, HOME (of that user), EGET_CONFIG, EGET_GITHUB_TOKEN,
# EGET_BIN, EGET_BIN_DIR, EGET_CACHE_DIR, EGET_TIMEOUT (seconds per eget call),
# EGET_RETRIES.

set -uo pipefail

: "${EGET_USER:?}" "${HOME:?}" "${EGET_CONFIG:?}" "${EGET_BIN:?}" "${EGET_BIN_DIR:?}" \
  "${EGET_CACHE_DIR:?}"
EGET_TIMEOUT="${EGET_TIMEOUT:-1800}"
EGET_RETRIES="${EGET_RETRIES:-3}"
export NO_COLOR=1

state_dir="$HOME/.config/eget"
# eget resolves the "~" of cache_dir in eget.toml from the passwd entry of the
# user it runs as, not from HOME: this is a directory of root's.
pkg_cache="$EGET_CACHE_DIR/pkg-cache"
failed=()
output="$(mktemp)"

# shellcheck disable=SC2329  # called by the trap
finish() {
  rm -f -- "$output"
  # The downloads are of no use after the run and add up to hundreds of MB
  rm -rf -- "$pkg_cache"
  # -h: change symlinks themselves, never what they point to
  chown -Rh -- "$EGET_USER:" "$state_dir" "$EGET_BIN_DIR"
}
trap finish EXIT

# stdin at /dev/null: an asset prompt fails instead of waiting forever.
# `timeout`: eget has no read timeout, a stalled download would hang.
# sed: drop the CR of CRLF lines (GitHub's error bodies), then keep only the last
# state of each progress bar.
run_eget() {
  timeout -k 10 "$EGET_TIMEOUT" "$EGET_BIN" "$@" </dev/null 2>&1 \
    | sed -u -e 's/\r$//' -e 's/.*\r//' -e 's/\x1b\[[0-9;]*[A-Za-z]//g' \
    | tee "$output"
  return "${PIPESTATUS[0]}"
}

# eget reuses a cached file for a URL package however old it is
rm -rf -- "$pkg_cache"

if ! run_eget update --all --retries "$EGET_RETRIES"; then
  failed+=("eget update --all")
fi

url_packages=()
while read -r _ name repo error; do
  if [[ "$repo" =~ ^\(https?:// && "$error" == *"installed tag is empty"* ]]; then
    url_packages+=("$name")
  else
    failed+=("$name (check)")
  fi
done < <(grep '^check_failed ' "$output")

for name in "${url_packages[@]}"; do
  # Only eget.toml knows how to install it under its name
  if ! grep -qF "[packages.$name]" "$EGET_CONFIG"; then
    echo "Skipping $name: installed from a URL, but not listed in $EGET_CONFIG"
    continue
  fi
  echo "Downloading $name again: installed from a URL, eget cannot check its version"
  run_eget install --retries "$EGET_RETRIES" "$name" || failed+=("$name")
done

if ((${#failed[@]})); then
  printf 'FAILED: %s\n' "${failed[@]}" >&2
  exit 1
fi
echo "All eget packages are up to date"
