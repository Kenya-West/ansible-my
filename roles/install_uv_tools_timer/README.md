# install_uv_tools_timer

Installs a system-scope oneshot `uv-tools-upgrade.service` and
`uv-tools-upgrade.timer`. Every Saturday at 04:00 (randomized up to 2h,
`Persistent=true`) the service runs as `standard_user`, with that user's
`HOME` so `~/.config/uv/uv.toml` mirrors apply:

1. `uv self update` (skip with `uv_tools_self_update: false`; a failure is
   logged and ignored, `ExecStart=-…`),
2. `uv tool upgrade --all`.

uv is user-scoped: `install_packages_python_concurrent` installs it to
`~/.local/bin/uv` with the standalone installer and installs
`packages_python_list` as that user. The role fails if that binary is missing;
the service is skipped (`ConditionPathExists`) if uv disappears later.

topgrade's own `uv` step is disabled (`topgrade_disable_steps`), so this unit is
the only thing that updates uv and its tools.

Override via `uv_tools_*` variables; `role_state: absent` removes the units.
