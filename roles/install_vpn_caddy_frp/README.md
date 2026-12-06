install_vpn_caddy_frp
=====================

Deploys frps (`fatedier/frps`, container `frps`) on a `vpn_caddy` host and
serves the frp clients that relate to it. Nothing is published to the
internet unless a client asks for it: the host keeps 22, 80 and 443.

Clients are not declared here. They are the hosts of `proxy_client` whose
`host_relations` resolve `vpn_caddy`/`frps` to this host, the same relation
their frpc ([install_proxy_client_frpc](../install_proxy_client_frpc/README.md))
resolves. Each client's `proxy_client_frpc_proxies` decides what this frps
publishes and what Caddy routes to it.

What a server gets
------------------

| What | Where | When |
|---|---|---|
| frpc over wss | `wss://<domains_keys.main>:443/~!frp`, Caddy → `frps:7000` | some client has `protocol: wss` (the default) |
| frpc over tcp | host port `frp_server_port` (7000), `UFW_MANAGED` | some client has `protocol: tcp` |
| tcp proxy, `expose: loopback` (default) | `127.0.0.1:<remote_port>` of the host | |
| tcp proxy, `expose: public` | `<remote_port>` of the host, `UFW_MANAGED` | |
| tcp proxy, `caddy_path: true` | `https://<main>/internal-network/predefined/frps/proxy/web/<remote_port>/`, optional `basic_auth` | |
| http proxy | `https://<custom_domains>`, Caddy → frp vhost `frps:8080` | |
| Dashboard | `127.0.0.1:7500` of the host: `ssh -L 7500:127.0.0.1:7500 <host>` | always |
| Dashboard on a domain | `https://<domains_keys.frps>`, Caddy → `frps:7500`, the dashboard's own login | the host's `domains_keys.frps` is set |
| Metrics | `https://<main>/internal-network/predefined/frps_exporter/metrics` (`frps_web_telemetry_path`), basic_auth of `frps_exporter_server_users` | always |

The role checks, per server, that every remote port lies in the allowed
ranges (22001-22089 and 22501-22589; by convention the first for Caddy paths,
the second for published ports) and is taken once, that custom domains are
taken once, and that a client names its proxies once. frpc logs in with
`user = <client inventory_hostname>`, so two clients may use the same proxy
name.

### The cover of REALITY

On hosts where 443 is the Remnawave node, REALITY hands other TLS to the
cover nginx ([install_vpn_caddy_caddy](../install_vpn_caddy_caddy/README.md)),
which answers the main domain with its fake site and passes only
`/internal-network/` to Caddy. frp's WebSocket path is fixed (`/~!frp`), so
while the server has wss clients the role writes `cover/locations.d/frp.conf`
for it, checks the cover with `nginx -t` and reloads it; without wss clients
the file is removed and a prober asking for `/~!frp` meets the fake site. The
cover must include `locations.d` (caddy.yaml or cover.yaml since this was
added), or the role fails.

Custom domains of http proxies are not cover names: on a cover host they
reach Caddy once their certificate is issued (HTTP-01 goes to Caddy) and
cover.yaml has run again, which makes them names nginx hands to Caddy.

### The dashboard on a domain

Set `frps` in the host's `domains_keys` (host_vars `0_all/1_domains.yaml`):

```yaml
domains_keys:
  main: ...
  frps: frps.example.com
```

Caddy then serves the dashboard there with its certificate; the login is
`frp_dashboard_user` / `frp_dashboard_password`. Unset, the dashboard stays on
`127.0.0.1` only. The domain needs an A record to the host:
`kwtoolset/remap_dns_records` only builds records from `main`, `main_extra`
and `remna_node`, so add it to `dns_records_addition` (or set it by hand), as
for the other service domains. On a cover host it reaches Caddy once its
certificate is issued and cover.yaml has run again, like any other domain of
the host (`domains`).

Role Variables
--------------

Inventory (read by frpc through `hostvars`):

- `frp_server_port` (group_vars/vpn_caddy/frp.yaml): bindPort, 7000.
- `frp_auth_token`, `frp_dashboard_password` (vpn_common secrets).
- `frps_web_telemetry_path`, `frps_exporter_server_users` (metrics).
- `domains_keys.frps` (optional): the domain of the dashboard.

Defaults ([defaults/main.yml](defaults/main.yml)): `frps_image_tag`,
`frp_dashboard_port`, `frps_metrics_port`, `frp_vhost_http_port`, the port
ranges, `frps_client_group` / `frps_relation_group` /
`frps_relation_component`, and `frps_cover_*`.

Tags: `update_config_hard` (render, down, up), `update_config_soft` (render,
restart), `update_image_hard`, `update_image_soft`,
`restart_container_hard`, `restart_container_soft`.

`update_config_soft` ends with `docker compose restart`, which keeps the
container as it was created: it only picks up `frps.toml`. Anything in
docker-compose.yml (published ports, the Caddy labels of new clients, proxies
or `domains_keys.frps`, the image) needs `update_config_hard` or an untagged
run, which recreates the container.

Example Playbook
----------------

[playbooks/reverse_proxy/frp.yaml](../../playbooks/reverse_proxy/frp.yaml);
[playbooks/scenarios/frp.yaml](../../playbooks/scenarios/frp.yaml) runs the
servers, then the clients.
