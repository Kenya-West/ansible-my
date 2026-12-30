#!/bin/bash
# unschedule_autorestic.sh <unit dir> <unit name,...> <cron job name>...
# Removes whatever exists of the autorestic timers, services and root cron jobs, and
# ends autorestic if it is running or hangs. Every step is independent; exits 1 if
# one failed.
set -uo pipefail
unit_dir=${1:?unit directory}; IFS=, read -ra units <<<"${2:?unit names}"; shift 2
rc=0
fail() { echo "FAILED: $*"; rc=1; }

for name in "${units[@]}"; do
  [[ $name == *autorestic* ]] || { fail "refusing to remove unit '$name'"; continue; }
  for unit in "$name.timer" "$name.service"; do
    [[ -e $unit_dir/$unit || -L $unit_dir/$unit ]] || continue
    # disable also removes the links in *.wants
    timeout 60 systemctl disable --now "$unit" >/dev/null 2>&1 || echo "could not stop $unit cleanly"
    rm -f "${unit_dir:?}/${unit:?}" && echo "removed $unit" || fail "$unit"
  done
done
timeout 60 systemctl daemon-reload || fail "systemctl daemon-reload"

# Ansible writes "#Ansible: <name>" and the job on the next line
if current=$(crontab -l 2>/dev/null); then
  for name in "$@"; do
    kept=$(awk -v marker="#Ansible: $name" '
      after { after = 0; if (/autorestic/) next }
      $0 == marker { after = 1; next }
      { print }' <<<"$current") || { fail "cron job $name"; continue; }
    [[ $kept != "$current" ]] || continue
    if printf '%s\n' "$kept" | crontab -; then
      echo "removed the cron job $name"
      current=$kept
    else
      fail "cron job $name"
    fi
  done
fi

# autorestic, the shells that run its scripts, and what they started (restic, rclone)
running() {
  pgrep -f '^([^ ]*/)?autorestic( |$)|^([^ ]*/)?(ba)?sh .*autorestic/scripts/(update|update-cron|forget)[.]sh'
}
with_children() {
  local pid
  for pid in "$@"; do echo "$pid"; with_children $(pgrep -P "$pid"); done
}
pids=$(with_children $(running) | sort -u)
if [[ -n $pids ]]; then
  kill $pids 2>/dev/null
  for _ in {1..15}; do kill -0 $pids 2>/dev/null || break; sleep 2; done
  kill -KILL $pids 2>/dev/null
  [[ -z $(running) ]] && echo "stopped a running autorestic" || fail "autorestic is still running"
fi
exit "$rc"
