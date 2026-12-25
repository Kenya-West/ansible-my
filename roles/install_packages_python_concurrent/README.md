# install_packages_python_concurrent

Installs uv and the tools of `packages_python_list` for `standard_user`
(`uv_user`). uv is user-scoped:

1. uv is installed to `~/.local/bin/uv` with the standalone installer
   (`uv_installer_url`, `UV_NO_MODIFY_PATH=1`), only if that file is missing.
   It updates itself through `install_uv_tools_timer` (`uv self update`).
2. `uv tool install <tool>` runs in parallel (GNU parallel, `run-parallel-cmds.sh`,
   per-command timeout `packages_python_timeout`) as that user, into
   `~/.local/share/uv/tools` with binaries in `~/.local/bin`.
3. Tools of `packages_python_list` still installed for root by older runs are
   uninstalled from root (`uv_root_tools_cleanup`); other root tools are kept.

The `astral-uv` snap is in `packages_list.uninstall.snap`
(inventory/group_vars/general_vps_prepare/packages.yaml).
Weekly upgrades: `install_uv_tools_timer`.
