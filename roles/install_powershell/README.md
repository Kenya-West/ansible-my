install_powershell
==================

Guard rail for hosts whose CPU cannot run the latest PowerShell: installs an
older release from its GitHub `.deb` (checksum verified, downgrading if needed),
holds the package and checks that `pwsh` runs. On every other host it does
nothing, and `deb-get` installs the latest release as before.

It also adds `powershell` to `packages_deb_skip_list`, so `install_packages_deb`
later in the same run leaves the pinned package alone, and removes it from
`/etc/deb-get/installed`, so the daily `deb-get upgrade` run by topgrade does not
try to replace the held package.

Role Variables
--------------

| Variable | Default | Meaning |
| --- | --- | --- |
| `powershell_version` | `""` | Release to install and hold on any host. |
| `powershell_version_without_x86_64_v2` | `v7.6.10` | Used on x86_64 CPUs without SSE4.1, SSE4.2 or POPCNT, where PowerShell 7.7 aborts at start. |

A held release gets no updates: raise the version to take a newer 7.6 patch.
To go back to the latest release, set the variable to `""` and run
`apt-mark unhold powershell` on the host; the next `packages_deb.yaml` run
installs the latest release and registers it with deb-get again.

Example Playbook
----------------

    - hosts: servers
      become: true
      roles:
        - install_powershell
