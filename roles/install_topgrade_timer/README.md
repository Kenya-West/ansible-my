# install_topgrade_timer

Installs a system-scope oneshot `topgrade.service` and `topgrade.timer`, daily
by default (randomized up to 2h, `Persistent=true`). The `topgrade` binary is
installed by deb-get: the role requires deb-get and `topgrade` in
`packages_deb_list`, and if topgrade is missing it installs it through the
`install_packages_deb` role (failing if that does not work). The service is skipped (`ConditionPathExists`) if the
binary is missing.

Runs `topgrade --allow-root --yes --no-retry --no-self-update` plus
`--disable <step>` for each of `topgrade_disable_steps` (default: `containers`).
Override via `topgrade_*` variables; `role_state: absent` removes the units.
