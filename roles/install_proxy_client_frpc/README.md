install_proxy_client_frpc
=========================

Deploys frpc (`fatedier/frpc`) on a `proxy_client` host: one container
`frpc-<server>` and one `config-frpc/<server>.toml` per frps server, in
`~/proxy-client/frpc`. The servers run
[install_vpn_caddy_frp](../install_vpn_caddy_frp/README.md), which reads the
same variables to publish ports and route Caddy for this host.

Which servers
-------------

The host's `host_relations` (`0_all/1_domains.yaml`), resolved for
`vpn_caddy`/`frps` by `kwtoolset/resolve_host_relations` (the playbook runs it
first). Usually nothing to add: `host_relations.default` is the server.

```yaml
host_relations:
  default:
    hosts:
      - host: play2go-nl-3          # frpc tunnels to play2go-nl-3
  vpn_caddy:                        # optional, only to differ from default for frp
    components:
      frps:
        hosts:
          - host: inet-fr-1
            protocol: tcp           # wss (default) | tcp
```

Every resolved host gets a tunnel (several hosts mean redundant tunnels, not
failover), and must be in `vpn_caddy`. `protocol` is the only frp key of a
relation entry:

- `wss` (default): `wss://<server domains_keys.main>:443/~!frp`, through the
  server's Caddy (and the cover of REALITY). Nothing extra is published.
- `tcp`: frp's own protocol to `frp_server_port` (7000), which the server then
  publishes.

The token is the server's `frp_auth_token`. frpc logs in with
`user = <inventory_hostname>`.

What to tunnel
--------------

`proxy_client_frpc_proxies`, the same for every server:

| Key | | |
|---|---|---|
| `name` | required | unique per host |
| `type` | `tcp` (default) or `http` | |
| `local_ip` | `127.0.0.1` | frpc runs with `network_mode: host` |
| `local_port` | required | |
| `remote_port` | tcp: required | 22001-22089 or 22501-22589 |
| `expose` | tcp: `loopback` (default), `public` or `none` | where the server publishes `remote_port`; `none` by default with `caddy_path` |
| `caddy_path` | tcp: `false` | Caddy routes `https://<server main>/internal-network/predefined/frps/proxy/web/<remote_port>/` to it, prefix stripped |
| `basic_auth` | with `caddy_path` | `[{name, password, hash_scheme: bcrypt}]` |
| `custom_domains` | http: required | Caddy serves them (TLS) and frp routes by Host; DNS is yours |
| `host_header_rewrite` | http | |

### SSH to a host behind NAT

```yaml
proxy_client_frpc_proxies:
  - name: ssh
    local_port: 22
    remote_port: 22501              # 127.0.0.1:22501 of the server only
```

```sh
ssh -J <user>@<server> -p 22501 <user>@127.0.0.1
```

and for Ansible, in the host's host_vars:

```yaml
ansible_host: 127.0.0.1
ansible_port: 22501
ansible_ssh_common_args: "-o ProxyJump=<user>@<server domain or IP>"
```

### HTTP

```yaml
proxy_client_frpc_proxies:
  - name: node_exporter             # https://<server main>/internal-network/predefined/frps/proxy/web/22001/metrics
    local_port: 9100
    remote_port: 22001
    caddy_path: true
    basic_auth:
      - name: prometheus
        password: "{{ some_secret }}"
  - name: app                       # https://app.example.tld
    type: http
    local_port: 8080
    custom_domains: [app.example.tld]
```

Role Variables
--------------

See [defaults/main.yml](defaults/main.yml) and
[group_vars/proxy_client/frpc.yaml](../../inventory/group_vars/proxy_client/frpc.yaml).
`proxy_client_frpc_client_dashboard_password` comes from the setup secrets
(`z_common_hosts_secrets/proxy_client`). The frpc dashboards listen on
`127.0.0.1` from `proxy_client_frpc_client_dashboard_port` (7400) on, one
port per server.

Tags are those of install_vpn_caddy_frp. A server leaving the relations loses
its config file and its container (compose `--remove-orphans`) on the next
`update_config_hard` or untagged run.

Example Playbook
----------------

[playbooks/reverse_proxy/frpc.yaml](../../playbooks/reverse_proxy/frpc.yaml),
or [playbooks/scenarios/frp.yaml](../../playbooks/scenarios/frp.yaml) for
servers and clients.
