# configure_infra_billing

Adapter between this inventory and the
[`kenyawest.infra_billing`](https://github.com/Kenya-West/infra-billing-ansible-collection)
collection (installed from `roles/requirements.yaml`). The collection talks to
infra-billing; this role decides **what** is sent for each billing server:

- selects the nodes whose `host_relations` resolve to this server
  (`analytics_server` / `infra_billing`), through `kwtoolset/resolve_host_relations`;
- takes the country from each node's `country_code_upper`;
- maps inventory variables to the collection's role:

| Inventory variable | Collection variable |
|---|---|
| `infra_providers` | `infra_billing_catalog` |
| node `infrastructure` + `infra_billing_service` | `infra_billing_hosts` |
| `infrastructure_domains` | `infra_billing_domains` |
| `infra_billing_domain_bindings` and every other `infra_billing_*` | same name |

Data model, credentials, provider identities, sync behavior, pull rules and
error messages are documented in the
[collection README](https://github.com/Kenya-West/infra-billing-ansible-collection#readme).
Inventory examples are in the
[wiki](https://github.com/Kenya-West/ansible-my/wiki/Infrastructure-providers-and-billing)
and in the [providers](../setup/server/templates/host/infrastructure/providers.yaml.j2) and
[domains](../setup/server/templates/host/infrastructure/domains.yaml.j2) templates.

Role defaults: [defaults/main.yml](defaults/main.yml). The former
`infra_billing_provider_bindings` variable is refused when non-empty.

## Playbooks

All are in `playbooks/observability/server/` and run on the controller without SSH.

| Playbook | Purpose |
|---|---|
| `infra_billing_read.yaml` | Read only, prints totals |
| `infra_billing_show.yaml` | Read only, prints projects, services, UUIDs and inventory matches |
| `infra_billing_sync.yaml` | Reconcile the whole catalog, nodes and domains; refresh every enabled connector account |
| `infra_billing_domains.yaml` | Reconcile only domains and the accounts they use |
| `infra_billing_pull.yaml` | Update existing values in `host_vars/<host>/0_all/3_infrastructure.yaml` |

Preview the last three with `--check` (add `--diff` for the pull):

```sh
ansible-playbook -i inventory/production.yml \
  playbooks/observability/server/infra_billing_sync.yaml --limit=<server> --check
```

- The full sync refreshes connector accounts on every run, so it is never a
  no-op. Use `-e infra_billing_sync_all_accounts=false` to skip that.
- The pull file is set by `infra_billing_pull_host_file_template`.

To add one host, use [setup/infra_billing_host](../setup/infra_billing_host/README.md);
to regenerate the catalog, [setup/infra_providers](../setup/infra_providers/README.md).

## Tests

```sh
python3 -m unittest discover -s roles/configure_infra_billing/tests -v
```

They run the playbooks above against a mock API with the installed collection.
