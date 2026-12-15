# install_unattended_upgrades

Installs `unattended-upgrades` and replaces the stock `apt-daily-upgrade` run
(`APT::Periodic::Unattended-Upgrade "0"`) with two systemd timers, both at
04:00 in `unattended_upgrades_timezone` (default `Asia/Tokyo`, UTC+9):

- `unattended-upgrades-daily` — Monday..Friday and Sunday. Installs everything except
  packages matching `unattended_upgrades_reboot_packages` (kernel, libc,
  systemd, ... — things that need a reboot to take effect). Never reboots.
- `unattended-upgrades-reboot` — Saturday. Installs everything and reboots
  if `/run/reboot-required` appears (`Automatic-Reboot`).

Checks: Debian-family OS, `OnCalendar` expressions validated with
`systemd-analyze calendar`, the merged config validated with
`unattended-upgrade --dry-run`. `role_state: absent` removes the units and
config and restores the stock periodic setting.
