#!/bin/bash
# remove_autorestic.sh <old project dir> <restic of the package> <home> <keys known>
# <keys known> is true if the inventory has every repository key of the old configs.
# Prints what it removed and kept. A step that fails does not stop the others; the
# script then exits 1.
set -uo pipefail
dir=${1:?} restic=${2:?} home=${3:?} keys_known=${4:?}
rc=0
fail() { echo "FAILED: $*"; rc=1; }

# eget updates every tool it has on record, which would bring autorestic back
for file in {"$home",/root}/.config/eget/{eget,installed}.toml; do
  [[ -f $file ]] && grep -qi '^[[:space:]]*\[.*autorestic' "$file" || continue
  # cat keeps owner and mode
  if tmp=$(mktemp) \
    && awk '/^[[:space:]]*\[/ { skip = tolower($0) ~ /autorestic/ } !skip' "$file" >"$tmp" \
    && cat "$tmp" >"$file"; then
    echo "removed the autorestic entry from $file"
    rm -f "${tmp:?}"
  else
    fail "could not remove the autorestic entry from $file"
  fi
done

if [[ -e /usr/local/bin/autorestic ]]; then
  rm -f /usr/local/bin/autorestic && echo "removed /usr/local/bin/autorestic" || fail /usr/local/bin/autorestic
fi

# `autorestic install` put a restic there that hides the one of the package
old=/usr/local/bin/restic
if [[ -f $old && ! -L $old && $restic != "$old" ]]; then
  if "$restic" version >/dev/null 2>&1 && ! dpkg -S "$old" >/dev/null 2>&1; then
    rm -f "${old:?}" && echo "removed $old, $restic is used now" || fail "$old"
  else
    echo "KEPT $old: $restic does not run, or a package owns it"
  fi
fi

[[ -d $dir ]] || exit "$rc"
config=$dir/config/.autorestic.yaml
if [[ $keys_known != true ]]; then
  echo "KEPT $dir: its config has a repository key that is not in the inventory. Save the key, then delete the directory"
  exit "$rc"
fi

# Only the files the role and autorestic wrote
rm -f "${config:?}" "${config:?}".*~ "${dir:?}"/config/.autorestic.{env,lock.yml} "${dir:?}"/config/excludes/excludes-*.txt
for name in check fix forget-all forget info key list ls-latest masterkey rclone-pass restore-specific \
  restore stats-latest stats-raw stats unlock-force unlock update-cron-debug update-cron update; do
  rm -f "${dir:?}/scripts/${name:?}.sh"
done
find "$dir" -depth -type d -empty -delete
if [[ -d $dir ]]; then
  echo "KEPT files in $dir that the role did not create:"
  find "$dir" -type f | head -20
else
  echo "removed $dir"
fi
exit "$rc"
