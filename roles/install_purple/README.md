# install_purple

Installs [Purple](https://github.com/erickochen/purple) on the controller and
keeps the SSH config in step with the inventory. Purple has no background sync
(its `auto_sync` runs only when its UI opens), so `purple-sync.timer` runs
`purple sync --remove` hourly as `purple_user`, and the role once per run.

```bash
ansible-playbook -i inventory/production.yml -i inventory/staging.yml playbooks/base/purple.yaml
systemctl start purple-sync.service   # sync now
journalctl -t purple-sync
```

Do not target servers: the provider tokens are written to `~/.purple/providers`.

| File | Written by |
| --- | --- |
| `~/.ssh/config` | you; the role only adds two `Include` lines at the top |
| `~/.ssh/config.d/purple` | Purple: all hosts of all providers |
| `~/.ssh/config.d/purple_overrides` | the role, from the inventory |
| `~/.purple/providers` | the role, from `purple_providers` (0600) |

ssh keeps the first value it reads: the overrides win over Purple's entries,
and those win over entries of the same name further down in `~/.ssh/config`.

## Overrides

Purple has one user and port per provider and does not read NetBox's local
config context. Hosts whose `ansible_user`, `ansible_port` or `ansible_host`
differ are written to `purple_overrides`. The timer does not refresh them; run
the playbook after changing one. Aliases are as Purple builds them with an
empty `alias_prefix`: `local_devices-1` becomes `local-devices-1`.

## Windows (WSL)

With `windows_user` set, the same two files are copied to
`C:\Users\<windows_user>\.ssh\config.d`, by the role and then by the service
after every successful sync, and `C:\Users\<windows_user>\.ssh\config` gets the
`Include` lines. Everything on Windows that reads this config (ssh.exe, VS Code,
XPipe) then sees the hosts. The name must be spelled exactly as in `C:\Users`:

```yaml
# inventory/group_vars/all/z_common_hosts_secrets/1_general_vps_prepare/windows.yaml (git-ignored)
windows_user: Some-User
```

ssh.exe rejects its whole config when another account may write to an included
file, so the role runs it once and takes the `Include` lines out if it fails.

The copy is one way: edits to the files on Windows are lost. The timer runs only
while WSL does. Private keys are not copied; Windows uses its own `~/.ssh`.

## Providers

`purple_providers` defaults to NetBox, with the URL of the inventory and
`netbox_token`. Setting it replaces the list, so repeat the `netbox` entry:

```yaml
purple_providers:
  - id: netbox
    url: "{{ purple_netbox_url }}"
    token: "{{ netbox_token }}"
    user: "{{ purple_user }}"
    alias_prefix: ""
  - id: hetzner
    token: "{{ hetzner_token }}"
    user: root
    alias_prefix: hetzner
```

- Providers added in Purple's UI are overwritten by the next run of the role.
- When one provider fails, the file is not written for any of them.
- Hosts of a provider removed from the list stay. Delete
  `~/.ssh/config.d/purple` and start the service to rebuild the file.

`role_state: absent` removes all of it but your own part of `~/.ssh/config`.
