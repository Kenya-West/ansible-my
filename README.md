# 🚀 Ansible Infrastructure Automation

An opinionated and comprehensive Ansible automation suite for managing VPS infrastructure, focusing on VPN services, monitoring, backups, and security hardening.


<div align="center">

Project stack:

[![Ansible](https://img.shields.io/badge/ansible-black?style=flat&logo=ansible&logoColor=white)](https://www.ansible.com/)
[![Python](https://img.shields.io/badge/python-black?style=flat&logo=python&logoColor=white)](https://www.python.org/)
[![PowerShell](https://img.shields.io/badge/powershell-black?style=flat&logo=powershell&logoColor=white)](https://github.com/PowerShell/PowerShell)

Deploy stack:

[![Docker](https://img.shields.io/badge/docker-black?style=flat&logo=docker&logoColor=0DB7ED)](https://www.docker.com/)
[![Prometheus](https://img.shields.io/badge/Prometheus-black?style=flat&logo=Prometheus&logoColor=E6522C)](https://prometheus.io/)
[![Grafana](https://img.shields.io/badge/grafana-black?style=flat&logo=grafana&logoColor=F46800)](https://grafana.com/)
[![VictoriaMetrics](https://img.shields.io/badge/VictoriaMetrics-black?style=flat&logo=VictoriaMetrics&logoColor=442650)](https://victoriametrics.com/)
[![VictoriaLogs](https://img.shields.io/badge/VictoriaLogs-black?style=flat&logo=VictoriaLogs&logoColor=562A65)](https://victorialogs.com/)
[![WireGuard](https://img.shields.io/badge/WireGuard-black?style=flat&logo=WireGuard&logoColor=88171A)](https://www.wireguard.com/)
[![Restic](https://img.shields.io/badge/Restic-black?style=flat&logo=Restic&logoColor=FF5722)](https://restic.net/)
[![Autorestic](https://img.shields.io/badge/Autorestic-black?style=flat&logo=Autorestic&logoColor=4CAF50)](https://autorestic.vercel.app/)
[![Caddy](https://img.shields.io/badge/Caddy-black?style=flat&logo=Caddy&logoColor=2E7D32)](https://caddyserver.com/)
[![FRP](https://img.shields.io/badge/FRP-black?style=flat&logo=FRP&logoColor=FF5722)](https://github.com/fatedier/frp)
[![Remnawave](https://img.shields.io/badge/Remnawave-black?style=flat&logo=Remnawave&logoColor=3BC9DB)](https://remna.st/)

Other links:

[![Telegram](https://img.shields.io/badge/Telegram-black?style=flat&logo=Telegram&logoColor=26A5E4)](https://t.me/kenyawestdev/4)
[![License](https://img.shields.io/badge/license-MIT-black?style=flat)](https://opensource.org/licenses/MIT)

</div>

## 🧾 Infrastructure providers and billing

Provider/account metadata and flexible host billing/top-up policies are kept as
private YAML, independent of Remnawave or any billing application. Dedicated
read/sync playbooks project this data into infra-billing only, with check-mode
previews and explicit service-export opt-in.

See [the data model, examples and usage](https://github.com/Kenya-West/ansible-my/wiki/Infrastructure-providers-and-billing).

## 🖼️ Screenshots

<details>
  <summary>Click to expand</summary>
  <div align="center">

   ![Prometheus](<docs/Images/screenshot-prometheus-1.png>)
   ![Remnawave](<docs/Images/screenshot-remnawave-1.png>)
   ![VictoriaLogs](<docs/Images/screenshot-victorialogs-1.png>)
   ![Caddy](<docs/Images/screenshot-caddy-1.png>)
   ![Caddy](<docs/Images/screenshot-caddy-2.png>)
   ![Grafana](<docs/Images/screenshot-grafana-1.png>)
   ![Grafana](<docs/Images/screenshot-grafana-2.png>)
   ![Wireguard](<docs/Images/screenshot-wireguard-1.png>)

  </div>
</details>

## 📖 Terms agreements

- **VPS** = server = (control) node;
- **Central server**: a server where `analytics_server` group is deployed;
- **(Control) Node server**: a server where no `*_server` group is deployed, and where `vpn_node`, `analytics_node`, and `backup_restic_node` groups are deployed;
- **VPN** ≈ proxy. Sorry for this, but most of the time clients for proxies are called VPN clients and do work using TUN, mostly. So we refer to VPNs as a proxies in this project.

## 💭 Built with key concepts in mind

- VPS should be as autonomous as possible. That means:
   - No unnecessary connection should link your server;
   - Each server acts on its own, responsible for only business that runs inside the server;
   - Failure of one server should not affect others;
   - Servers should not know each other;
   - There is no central server unless it is necessary (for example, `analytics_server` group centralizes metrics gathering and only this). If necessary, it should be used only for one-direction link type, no bi-directional links allowed.

- Rely on cloud/SaaS/hosted services - popular ones, industrial standards, baked by corporations, or at least having long-term support. No unnecessary custom solutions;

- No SaaS or custom entities that cause VPS to depend on each other. That is why there is no, for example, a private CA that issues certificates - we use community's standard Let's Encrypt;

- Every VPS should be served as multi-purpose server that:
   - Has full set of necessary CLI and TUI apps for any data manipulation;
   - Is a ready-to-go platform to run Docker images;
   - Has fully-featured webserver (for our stack, it is [Caddy](https://github.com/homeall/caddy-reverse-proxy-cloudflare) based on [Lucas Lorentz' project](https://github.com/lucaslorentz/caddy-docker-proxy)) to run your apps;
   - Can act as proxy ([Remnawave](https://github.com/remnawave/panel), [FRP](https://github.com/fatedier/frp): frps on nodes, frpc on `proxy_client` hosts by their `host_relations`) and a VPN ([Wireguard](https://github.com/wg-easy/wg-easy));
   - Could be able to backup itself (via [Autorestic](https://github.com/cupcakearmy/autorestic) to cloud storages or Restic server);
   - Gives you a full-picture telemetry (setup `analytics_server` first, then deploy `analytics_node`) by metrics and maybe some logs (did not test logs much);

- Every role is a modular [Ansible group](https://docs.ansible.com/ansible/2.9/modules/group_module.html), that means that you can omit or add server capabilities simply by editing your inventory files;

- Containerize everything. If you need to run something, run it in a container. Only host-level execution if it is necessary or inevitable;

- Everything should be proxied from web server. That's why even if node exporter and Docker exporter run in host, they are exposed on `172.17.0.1` IP address, which is the default Docker bridge network IP address, and then proxied by Caddy. It is a single point to control access to your services.

## 🅰️ Key style decisions for this Ansible project

- Playbooks are organized in a way that allows you to run them in any order, but they are designed to be run sequentially for a complete setup;
- All playbooks are in plain list on root of the repository;
- Roles in `kwtoolset` are designed to be reusable and can be used in any playbook.

## 📃 Requirements

Despite the approach stands for making VPS as autonomous as possible, it still needs some centralization in terms of VPN/proxying management and analytics gathering. Here are hardware requirements for all cases:

1. Central server:

- CPU: 1 core;
- RAM: 4+ GB;
- Storage: 30+ GB, SSD/NVMe preferred;
- Location: any country that is not under heavy United states sanctions provided by SDN list from OFAC. That means correct work is not guaranteed in Russia, Belarus, Iran, North Korea, Syria, Cuba, Venezuela, and other countries that are under heavy sanction pressure.

2. Node server (fully-featured: VPN, analytics, backup):

- CPU: 1 core;
- RAM: 2+ GB;
- Storage: 20+ GB;
- Location: possibly any.

## ❔ Where do I get a VPS?

Good question! I usually go with the cheapest ones that meet the requirements above. Here are some options:

[DataPasa](https://datapasa.com) • [Rifty](https://rifty.org)

> [!NOTE]
> The developer is not affiliated with any of these services, and you should do your own research before choosing a VPS provider. It is not an offer.

## 🎯 Overview

This repository provides a complete infrastructure-as-code solution for setting up and managing:

- **🔧 VPS/Server Preparation**: Automated server setup with package installation and security hardening;
- **🌐 Web server**: Done with Caddy, can run or proxy anything;
- **🌐 VPN Infrastructure**: Complete VPN solutions with WireGuard, FRP, and Remnawave;
- **📊 Monitoring & Analytics**: Full observability stack with Prometheus, VictoriaMetrics, VictoriaLogs, Grafana, and exporters;
- **💾 Backup Solutions**: Automated backup systems using Autorestic;
- **🔒 Security**: UFW firewall, fail2ban, and SSH hardening;
- **🛠️ Custom Toolset**: Reusable Ansible roles for common tasks.

## ✨ Features

### 🏗️ Infrastructure Management
- **Server Preparation**: Automated setup of packages, Docker, shell configuration
- **Security Hardening**: SSH keys, password authentication disabling, firewall configuration
- **User Management**: Automated user creation and permission management
- **Package Management**: Support for apt, snap, and custom binary installations

### 🌍 VPN/proxy & Networking
- **Caddy Web Server**: Reverse proxy with automatic HTTPS
- **VPN Servers**: `wg-easy` setup
- **Remnawave Panel**: VPN/proxy management interface with subscription handling
- **FRP (Fast Reverse Proxy)**: Secure tunneling and port forwarding
- **Network Security**: UFW firewall rules and fail2ban protection

### 📈 Monitoring & Analytics
- **Prometheus**: Metrics collection and alerting
- **Grafana**: Beautiful dashboards and visualization
- **VictoriaMetrics**: High-performance metrics database
- **VictoriaLogs**: Log aggregation and analysis
- **Exporters**: Node, Docker, fail2ban, and custom exporters
- **Alertmanager**: Intelligent alerting and notification routing

### 💾 Backup & Recovery
- **Autorestic**: Encrypted, deduplicated backups with automation
- **rclone**: Cloud storage synchronization
- **Automated Scheduling**: Cron-based backup execution with monitoring

### 🧰 Custom Toolset (KWToolset)
A collection of reusable Ansible roles for common tasks:
- **Container Management**: Docker Compose operations
- **File Operations**: Template-based copying and processing
- **Environment Handling**: Dotenv processing and variable management
- **Network Utilities**: Port collection and management
- **System Utilities**: Directory creation, user credentials, JSON manipulation

## 🏗️ Architecture

The complete infrastructure should be as follows:

![Complete infrastructe diagram](<docs/Images/Ansible-my scheme.drawio.svg>)

This includes:
- **Central Server** (blue) with Prometheus, Grafana, VictoriaMetrics, VictoriaLogs, and Pushgateway. Designed to be a single instance for entire infrastructure;
- **Node Servers** (on the right) with VPN, Remnawave, FRP, monitoring exporters, and backup solutions. For the simplicity sake, there is only one node server on diagram above, but you can have as many as you want;
- Outer web with you and user on the left and right sides, respectively, accessing the central server and node servers via VPN/proxy;
- Outer web services like cloud storages, used for backups.

## 🚀 Quick Start

> [!NOTE]
> This project is aimed to work on Linux. For the sake of simplicity, it is assumed that distributive is Ubuntu 24.04+.

### Prerequisites

- **Ansible** 2.9+ with required collections
- **Python** 3.8+
- **SSH access** to target servers
- An inventory: a **static INI file**, or **NetBox** 4.5+ with an API token (see [Inventory](#inventory))
- **sudo privileges** on target servers

### Installation

Below is a short overview of the installation process.

Dive into [wiki](https://github.com/Kenya-West/ansible-my/wiki/Preparing-Ansible-environment) for detailed configuration steps. Here is a quick overview of what you need to do:

1. **Clone the repository**:
   ```bash
   git clone https://github.com/Kenya-West/ansible-my.git
   cd ansible-my
   ```

2. **Install Ansible dependencies**:
   ```bash
   ansible-galaxy install -r roles/requirements.yaml
   ```

3. **Install development tools** (optional):
   ```bash
   sudo apt update && sudo apt install pipx -y
   pipx install ansible-dev-tools
   pipx install ansible-lint
   pipx inject --include-apps ansible-lint ansible
   ```

### Inventory

The hosts and their groups live in one of two places. Every playbook works with
both, and the setup wizards add hosts to the one given with `-i`:

| | Static file | [NetBox](https://netboxlabs.com/) |
| --- | --- | --- |
| Inventory | `inventory/<env>.ini` | `inventory/<env>.yml` |
| Needs | nothing | NetBox 4.5+ and a `nbt_...` API token |

Step 1 of the configuration asks which one you want and creates it, on an empty
NetBox too. To initialize NetBox for an existing project, and import the hosts of
your INI files:

```bash
ansible-playbook -i inventory/production.yml playbooks/ansible/netbox/initialize.yaml   # --check shows the plan
```

See [`roles/setup/netbox`](roles/setup/netbox/README.md).

#### NetBox

`inventory/production.yml` and `inventory/staging.yml` (not in git) each read
one environment through
[`inventory_plugins/netbox_vars.py`](inventory_plugins/netbox_vars.py). That
plugin is `netbox.netbox.nb_inventory` that loads `inventory/group_vars/all/`
first. Ansible parses an inventory before it loads group_vars, so with the
stock plugin the token could not be a variable. The token is the variable
`netbox_token`, kept with the other secrets:

```yaml
# inventory/group_vars/all/z_common_hosts_secrets/0_all/1_inventory.yaml (git-ignored)
netbox_token: nbt_xxxx.yyyy   # read access is enough for plays; the setup wizards write
```

```bash
ansible-inventory -i inventory/production.yml --graph
```

Hosts are virtual machines (status *Active*), described by tags:

| Tag | Meaning |
| --- | --- |
| `env:<env>` | The host is in the `<env>` inventory (`inventory/<env>.yml`). A host may be in several. |
| `group:<group>` | The host is in `<group>` in every environment it is in. |
| `group:<group>@<env>` | The host is in `<group>` in `<env>` only, e.g. a production server that staging hosts also use as their analytics server. |
| `provider:`, `country:`, `region:`, `type:` | Descriptive; not read by the inventory. |
| `opt-in` | The host takes part in its groups only when `--limit` names it. |

`web` needs no tag: every host in `vpn_node` or `web_private` is in it,
besides the hosts tagged `group:web` explicitly (servers running Caddy).
The primary IPv4 is `ansible_host`. Per-host connection settings go into
the VM's *local config context* as `{"ansible": {...}}`: `ansible_host` (a
DNS name), `ansible_port`, `ansible_connection`, `ansible_become`,
`ansible_become_exe`. NetBox fields are available as `netbox_*` host
variables (`netbox_site`, `netbox_cluster`, `netbox_tags`, ...).

The setup wizards (`add_host_initial.yaml`, `add_host_private.yaml`,
`add_server_initial.yaml`) create the NetBox records themselves; see
[`roles/setup/common`](roles/setup/common/README.md).

**Opt-in hosts** (tag `opt-in`, e.g. the control machine; `[opt_in_skipped]` in a
static file, where `--limit` does not bring the groups back) stay in the inventory
and in `all`, so `hosts: localhost` and `delegate_to` work as always, but they
are taken out of their groups unless `--limit` names them:

```bash
ansible-playbook ... playbook.yaml                                      # skipped
ansible-playbook ... playbook.yaml --limit localhost                    # only localhost
ansible-playbook ... playbook.yaml --limit general_vps_prepare,localhost # the group and localhost
```

- They stay in `domain_controller` (plugin option `opt_in_keep_groups`).
- Plays on everything use `hosts: all:!opt_in_skipped`; a new `hosts: all` play
  that changes hosts should do the same.
- A skipped host is absent from everything built from a group, not only from
  plays: do not tag a `vpn_node`, `analytics_node` or `domain_management` host
  unless it should also leave the Remnawave nodes, the monitoring targets or the
  DNS sync (`sync_state.yaml` deletes the records of a host it does not see).
- A skipped host does not get the `group_vars` of the groups it left.

### Configuration

The configuration of this Ansible project is quite complex. It requires hundreds of variables to be set.

Luckily, [there are playbooks](https://github.com/Kenya-West/ansible-my/wiki/Initial-Configuration) that help you to set up the project the quick and simple way. Look for wiki to start with.

Dive into wiki for detailed configuration steps.

The steps are launchers of the roles under `roles/setup/`; each role's README has the details:

```bash
# 1. standard user; inventory in NetBox or in a static file (-i inventory/production.ini)
ansible-playbook -i inventory/production.yml playbooks/ansible/initial_configure_step1.yaml
# 2. secrets the nodes share, in inventory/group_vars/all/z_common_hosts_secrets
ansible-playbook -i inventory/production.yml playbooks/ansible/initial_configure_step2.yaml
# 3. a new host: its inventory record and inventory/host_vars/<hostname>/
ansible-playbook -i inventory/production.yml playbooks/ansible/node/add_host_initial.yaml
# 4. a new server: its inventory record and inventory/host_vars/<hostname>/ with its own secrets
ansible-playbook -i inventory/production.yml playbooks/ansible/server/add_server_initial.yaml
```

## 📖 Usage

The usage process of this Ansible project is quite complex, and because it is designed for modularity, there are several ways to run it.

Look for wiki to start with.

### General server preparation

You need to run the playbooks split in 3 steps to prepare a server with all components. [Look for wiki](https://github.com/Kenya-West/ansible-my/wiki/Run-VPS-prepare) to start with.

### Private node setup

Use [`playbooks/ansible/node/add_host_private.yaml`](playbooks/ansible/node/add_host_private.yaml)
for a LAN device or a VPS that will serve as a private HTTP origin. The
controller must already have SSH access, directly, through a forwarded port,
or via a jump host. Use `playbooks/profile/bootstrap_minimal.yaml` and then
`playbooks/profile/node_private.yaml`, both limited to the new host. See the
[private node setup notes](roles/setup/node/README.md#private-hosts) for SSH,
firewall, and monitoring requirements. The wizard does not set up public DNS,
TLS, or a relay.

### Analytics node setup

TBD

### VPN/proxy setup on node server

TBD

### Backup node setup

TBD

### Central server setup

TBD

## 🎯 Project structure

Playbooks:
- In `playbooks/` path, there is, unsurprisingly, a list of playbooks, dedicated to specific groups of servers:
   - `0_start_step_*.yaml`: contains automated steps to run base and bootstrap playbooks, decomposed to smaller steps to make it easier to debug and run;
   - `base/*.yaml`: concise playbooks for basic node setup, like installing packages, configuring shell/profile, and system hardening;
    - `install_vpn_caddy*.yaml`, `install_vpnremna_on_server_*.yaml`, `install_analytics_on_node*.yaml`, `install_analytics_on_server*.yaml`, `install_backup_on_node*.yaml`: playbooks that install specific services on the node and server, like VPN, analytics, and backup;
   - `ansible/initial_configure_step1.yaml`, `ansible/initial_configure_step2.yaml`, `ansible/netbox/initialize.yaml`, `ansible/node/add_host_initial.yaml` and `ansible/server/add_server_initial.yaml`: launchers of the roles under `roles/setup/`, which configure this project itself: the inventory file and the standard user, the secrets the nodes share, and a new node or server record with its `host_vars/` (a server's secrets included);

`inventory/group_vars`:
- `all/`: Variables applied to all hosts
- `analytics_node/`: Variables for the analytics_node group
- `analytics_server/`: Variables for the analytics_server group
- `backup_restic_node/`: Variables for the backup_restic_node group
- `backup_restic_server/`: Variables for the backup_restic_server group
- `domain_management/`: Variables for the domain_management group
- `general_vps_prepare/`: Variables for the general_vps_prepare group
- `git_sync/`: Variables for the git_sync group
- `matrix_server/`: Variables for the matrix_server group
- `proxy_client/`: Variables for the proxy_client group
- `vpn_node/`: Variables for the vpn_node group (Remnawave nodes and their companions)
- `vpn_server_remnawave/`: Variables for the vpn_server_remnawave group (the Remnawave panel)
- `web/`: Variables for the web group (every host running Caddy)
- `web_private/`: Variables for the web_private group (plain-HTTP private origins)

The `inventory/group_vars/all/z_common_hosts_secrets/` contains shared variables with for all roles that are considered secrets but should be shared to every host. The secrets of a server are not there: they live in that server's `host_vars/`, and the nodes read them through `host_relations`.

`inventory/host_vars`:
- `hostname-1`: Any variables that are specific to `hostname-1` a single host can be placed in `host_vars/` directory. This allows you to define host-specific configurations without cluttering the main playbooks. `hostname-1` is a placeholder for any hostname you want to configure.

> [!NOTE]
> The directories with hostnames are ignored by git, so you can place your secrets there without worrying about them being committed to the repository.

`assets`:
Contains static files and templates that are used by the playbooks. This includes:
- `hosts-list/common` - a list of files that can be used in playbooks/roles for templating or configuration purposes. Contains files for roles:
   - `analytics_node`: directory name `analytics-node`;
   - `analytics_server`: directory name `analytics-server`;
   - `backup_restic_node`: directory name `backup-restic-node`;
   - `backup_restic_server`: directory name `backup-restic-server`;
   - `general_vps_prepare`: directory name `general-machine-prepare`;
   - `vpn_caddy`: directory name `vpn-caddy` and `web-features-caddy`;
   - `proxy_client`: directory name `proxy-client`.

You can create your own directories here and use them in your playbooks/roles in this path: `assets/hosts-list/<your-hostname>/`, e.g. `assets/hosts-list/hostname-1/`. All playbooks will pick files up automatically and template them like a `common` ones.

> [!NOTE]
> The directories with hostnames are ignored by git, so you can place your secrets there without worrying about them being committed to the repository.

## 🎯 Playbook Organization

### Main Categories

| Category | Purpose | Examples |
|----------|---------|----------|
| **`0_start*`** | Complete server setup orchestration | `0_start.yaml`, `0_start_local.yaml` |
| **`base/*`** | Server preparation and hardening | `base/packages.yaml`, `base/bash.yaml` |
| **`install_analytics_*`** | Monitoring and analytics setup | `install_analytics_on_server.yaml` |
| **`install_backup_*`** | Backup solution deployment | `restic.yaml` |
| **`install_vpn_*`** | VPN infrastructure setup | `install_vpn_caddy.yaml` |
| **`install_web_*`** | Web services and features | `install_/caddy.yaml` |
| **`remove_*`** | Service removal and cleanup | `remove_vpn.yaml` |

### Playbook Dependencies

The `0_start.yaml` playbook orchestrates the complete setup:

```yaml
---
- import_playbook: maintenance/update.yaml
- import_playbook: base/packages.yaml
- import_playbook: base/eget.yaml
- import_playbook: base/docker.yaml
# ... and more
```

## 🧰 KWToolset - Custom Utility Roles

The `roles/kwtoolset/` directory contains reusable utility roles:

### Container Management
- **`compose_up`**: Start Docker Compose services
- **`compose_down`**: Stop and remove containers
- **`compose_pull`**: Pull container images in Docker Compose projects

### File Operations
- **`copy_files`**: Basic file copying
- **`copy_files_templating`**: Template-based file copying with variable substitution
- **`copy_files_dumb`**: Simple file copying without templating

### System Utilities
- **`create_dirs`**: Directory creation with permissions
- **`collect_ports`**: Network port collection and management
- **`collect_ports_range`**: Port range management
- **`envsubst_files`**: Environment variable substitution
- **`load_dotenv_to_facts`**: Load environment variables from .env files

### Data Processing
- **`modify_json_file`**: JSON file manipulation
- **`sanitize_dotenv`**: Environment file sanitization
- **`get_strings_from_file`**: Extract strings from files
- **`user_credentials_from_dotenv_to_dict`**: Process user credentials

### Archive Operations
- **`unzip`**: File extraction utilities

## 📁 Directory Structure

It is a standard Ansible project structure with a few customizations to fit the project's needs. Here is an overview of the directory structure:

```
ansible-my/
├── *.yaml                        # Playbooks
├── action_plugins/               # Python action plugins
├── inventory/                    # Inventories (<env>.yml for NetBox, <env>.ini static), group_vars, host_vars
├── group_vars/                   # Group-specific variables
├── host_vars/                    # Host-specific variables
├── roles/                        # Ansible custom roles
│   ├── kwtoolset/               # Custom utility roles
│   ├── setup/                   # Roles that configure this project itself (inventory, secrets, hosts)
│   ├── install_*/               # Installation roles
│   └── requirements.yaml        # Role dependencies
├── assets/                       # Static files and templates
├── scripts/                      # Utility scripts
└── ansible.cfg                   # Ansible configuration
```

## 🔒 Security Features

- **SSH Key Management**: Automated SSH key deployment
- **Password Authentication**: Disable password-based auth
- **Firewall Configuration**: UFW rules with sensible defaults
- **Fail2ban**: Intrusion prevention system
- **User Management**: Secure user creation and sudo configuration
- **SSL/TLS**: Automated certificate management with Certbot

## 📊 Monitoring Stack

### Components
- **Prometheus**: Metrics collection and storage
- **Grafana**: Visualization and dashboards
- **VictoriaMetrics**: High-performance metrics database
- **VictoriaLogs**: Log aggregation and analysis
- **Alertmanager**: Alert routing and notification
- **Blackbox Exporter**: Endpoint monitoring
- **Node Exporter**: System metrics
- **Docker Exporter**: Container metrics
- **Fail2ban Exporter**: Security metrics

### Monitoring Workflow
1. **Deploy analytics server**: Central monitoring hub
2. **Install node exporters**: On all monitored servers
3. **Configure Prometheus**: Automatic target discovery
4. **Set up dashboards**: Pre-configured Grafana dashboards
5. **Configure alerting**: Intelligent alert routing

## 💾 Backup Strategy

### Restic Backup Features
- **Encryption**: All backups are encrypted
- **Deduplication**: Efficient storage usage
- **Compression**: Reduced backup sizes
- **Incremental**: Only changed data is backed up
- **Automated**: Cron-based scheduling
- **Monitoring**: Backup job monitoring via Prometheus

### Backup Workflow
1. **Configure storage**: Set up backup repositories
2. **Deploy backup client**: Install on target servers
3. **Schedule backups**: Automated cron jobs
4. **Monitor backups**: Integration with monitoring stack
5. **Test restoration**: Regular restore testing

## 🤝 Contributing

1. **Fork the repository**
2. **Create a feature branch**: `git checkout -b feature/amazing-feature`
3. **Make your changes**
4. **Test thoroughly**: Ensure playbooks work as expected
5. **Commit changes**: `git commit -m 'Add amazing feature'`
6. **Push to branch**: `git push origin feature/amazing-feature`
7. **Open a Pull Request**

### Development Guidelines

- **Follow Ansible best practices**
- **Use meaningful variable names**
- **Add comments for complex logic**
- **Test on multiple environments**
- **Update documentation**

## 📚 Roadmap

- **Make roles idempotent**: Ensure all roles can be run multiple times without side effects. For example, there are multiple `ansible.builtin.shell` tasks that do not really check if teh action needs to be performed or not;
- **Publish reusable roles**: Extract common functionality into reusable roles for the Ansible Galaxy;
- **Improve documentation**: Add more examples and usage scenarios;
- **Avoid naming conflicts**: Ensure that role names and variable names do not conflict with existing Ansible Galaxy roles and own codebase. That means to add prefixes to roles and variables, e.g. `kwtoolset_` for custom roles.

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🙏 Acknowledgments

- **Ansible Community**: For the amazing automation platform
- **Role Contributors**: Authors of Galaxy roles used in this project
- **Open Source Projects**: All the tools and services integrated

Especially:
- [geerlingguy](https://github.com/geerlingguy) for his multiple Ansible for DevOps repos;
- [darkwizard242](https://github.com/darkwizard242) for making dense Ansible roles that are used in this project;
- [devsec](https://github.com/dev-sec) for his [Ansible Security Hardening](https://github.com/dev-sec/ansible-collection-hardening);
- [Oefenweb](https://github.com/Oefenweb) for [ansible-fail2ban](https://github.com/Oefenweb/ansible-fail2ban);
- Author of [template_tree](https://github.com/geluk/template_tree) script that is heavily used in this project to template and copy files;
- [fatedier](https://github.com/fatedier) for his work on [FRP](https://github.com/fatedier/frp), which is used for proxying and tunneling in this project;
- Maintainers of [wg-easy](https://github.com/wg-easy/wg-easy), one of the simplest and most user-friendly WireGuard VPN solutions available, which is used in this project for VPN management;
- Authors of [Caddy](https://github.com/caddyserver/caddy), a powerful, enterprise-ready, open-source web server with automatic HTTPS written in Go. [Lucas Lorentz' project](https://github.com/lucaslorentz/caddy-docker-proxy) and [him](https://github.com/lucaslorentz) for his work on Caddy reverse proxy with Docker support. [HomeAll](https://github.com/homeall/caddy-reverse-proxy-cloudflare) for their work on Caddy reverse proxy with Cloudflare support and making it the most powerful Caddy setup across GitHub!
- [Remnawave](https://github.com/Remnawave) maintainer for [the best VPN/proxy management panel](https://github.com/Remnawave/panel) available designed for scalability. Their [community](https://remna.st/docs/awesome-remnawave/) is very active and helpful, so you can always ask for help if you have any issues with the panel. Also [Jolymmiels](https://github.com/Jolymmiels) for his [Telegram shop bot](https://github.com/Jolymmiels/remnawave-telegram-shop), [maposia](https://github.com/maposia) for his [Telegram miniapp](https://github.com/maposia/remnawave-telegram-sub-mini-app) to view susbcription in the messenger, [legiz](https://github.com/legiz-ru) for [custom pages templates](https://github.com/legiz-ru/my-remnawave), [SmallPoppa](https://github.com/SmallPoppa) for design of [HTML fallback static pages](https://github.com/SmallPoppa/sni-templates);
- And many more contributors and maintainers of open source projects that make this project possible! Open PR to add your name here if you think you deserve it!

---

**Made with ❤️ for infrastructure automation**