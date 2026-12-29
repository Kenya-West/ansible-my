configure_remnawave_panel_generate_setup
========================================

Generates the chain setup of the Remnawave panel on the host it runs against
out of the facts of the nodes relating to that panel, and applies it through
the
[kenyawest.remnawave](https://github.com/kenya-west/remnawave-ansible-collection)
collection.

Three things have to agree for a chain to work: the **Remnawave Host** a
client connects to, the **routing rule** that catches it, and the
**outbound** that rule sends it through. They agree because they are all
derived in one pass from the same ordered list of exits - the role never
stores a route id, it computes one.

Which panel, which nodes
------------------------

The role configures the panel of the host it runs against: a host of
`vpn_server_remnawave`, reached at `https://<domains_keys.remnawave>` with that
host's own `vpn_server_remnawave_api_token` (and
`vpn_server_remnawave_custom_login_route_api_token` behind the Caddy custom
path). There is nothing to choose - run against several panels, each one is
configured with its own nodes.

A node of `vpn_server_remnawave_hosts_node_group` belongs to the panel when its
`host_relations` resolve to it, exactly as the node's own remna playbook
resolves them (`kwtoolset/resolve_host_relations`, group
`vpn_server_remnawave`, component `remna`):

```yaml
# host_vars/cloudrix-ru-11/0_all/1_domains.yaml
host_relations:
  default:
    hosts:
      - host: play2go-nl-3
```

What it generates
-----------------

**Exits** are the distinct domains of type `net-location`
(`vpn_deployment_domain_prefix.net_location.type`) published by the nodes. A
domain is one exit no matter how many Ansible hosts sit behind it, so a
round-robin record in front of two nodes stays a single Host in the panel,
bound to both.

**Chain entries** are distinct domains of type `chain-location`. Entries in
`vpn_server_remnawave_hosts_chain.entry_country_codes` (RU by default) keep
serving the existing direction. With `entry_global_for_non_global: true`,
shared global-geo nodes also become entries, **only for non-global exits**:
`RU-1 | by EU-1`, `RU-1 | by AS-1`, etc. This follows censorship geography,
not a hard-coded country list. Exclusive global nodes are not added to this
shared entry pool, and nodes without a chain domain cannot act as entries.

For every exit the role generates:

- one **direct host** on the exit's own domain, and
- one **chain host** per usable entry, addressed by the *entry's* domain and
  carrying the exit's route id, so `AS-1 | by RU-2` reaches the same exit the
  long way round.

An entry is not usable for an exit in its own country - there is no
`RU-1 | by RU-2` - or when the domains share a backing node (no self chains).
Pairs can be ruled out in either direction through
`vpn_server_remnawave_hosts_chain.exclude`. An exit with no usable entry gets
its direct host and no chain route id/rule. Its outbound may still be planned
by the inventory.

A direct host is attached to the inbound of its exit's config profile. A chain
host uses the **entry's transport**, but the **exit's access scope**: global
exits use `Default-Profile` (TCP) or `Default-xHTTP`; location exits use
`Reverse-<CODE>` or its `-xHTTP` variant; exclusive exits use their own profile
or its `-xHTTP` variant. It is addressed by and bound to the entry
(`vpn_server_remnawave_hosts_chain_bind_nodes: entry`). The entry node still
activates its own scope/transport profile for server routing. Its active
inbound must have compatible transport and REALITY settings with the host's
advertised inbound. Thus Russian exits through TCP/xHTTP global entries use
`Reverse-RU`/`Reverse-RU-xHTTP` in subscriptions, while the global entry runs
`Default-Profile`/`Default-xHTTP`.

Generated hosts default to the `firefox` fingerprint. SNI is blank when it
would duplicate the address, with `override_sni_from_address: true` retained.

For every *chained* exit it also generates one routing rule, sending the
exit's route id to the exit's outbound. The outbounds themselves, the
balancers and the default snippets are built in the inventory - see
[Snippets](#snippets).

**Nodes** are one per Ansible host relating to the panel that publishes
domains under `domains_keys.<vpn_server_remnawave_hosts_node_manage_key>`
(a host publishing none, such as the panel itself sitting in the node group
for its Caddy, is skipped and reported, and takes no part in anything the
role generates), named
`remna_node_name_in_panel` (the inventory hostname) - the same name generated
hosts bind to - activating the config profile of its [scope](#scopes) and
protocol, and reached at `remna_node_panel_address`:`remna_node_control_port`,
which follows the node's compose (`remna_node_control_port`, published onto
`remna_node_app_port`). They carry the tags, adopt, collide, prune and
publish-state rules the hosts do. The collection has no bulk module for nodes,
so each is its own module run. Run the nodes stage before the hosts one.

A panel's `vpn_server_remnawave_node_base_domains.main` and `.xray` accept
ordered lists (legacy strings still work). A node gets the first entry of each,
or what it selects through `domains_node.base_domains`; every selected typed domain is published without
creating additional node entities. Ownership remains `host_relations`, not
DNS suffix matching. REALITY server names cover every XRay catalog entry.
For identical labels under different bases, `vpn_server_remnawave_hosts_labels`
can use full FQDN keys, falling back to legacy label keys. Multiple
regional/protocol `all` outbounds use `...-all`, `...-all-2`, etc., and all
remain in the geo's balancer. See
[node domain catalogs and rollout](../setup/node/README.md#domains-of-a-vpn_node-host).

**Config profiles** are rendered from the base profiles of
`vpn_server_remnawave_config_profiles_base`
(`group_vars/vpn_server_remnawave/config_profiles.yaml`): every base profile as
it is, plus a variant of it for every location and exclusive scope some node
needs it for. See [Config profiles](#config-profiles).

**Internal squads** named in `vpn_server_remnawave_internal_squads_inbounds` are
granted the inbounds of the profiles their selectors pick. See
[Internal squads](#internal-squads).

**Tiers** (`vpn_tiers`) get an internal squad each, and every node an inbound
of the tiers it is for. See [Tiers](#tiers).

Config profiles
---------------

A node activates exactly one config profile, so the profile is chosen per
node, by its **scope** and the protocol it serves
(`remna_node_primary_protocol_type`). Direct hosts follow that profile; chain
hosts select the exit's access scope and the entry's transport instead.

### Scopes

| Scope | A node is in it when | Profile | Inbound tag |
| --- | --- | --- | --- |
| global | its `vpn_deployment_censorship_geo` is `global` | the base profile itself: `Default-Profile`, `Default-xHTTP` | the base tag: `VLESS_TCP_REALITY` |
| location | its censorship geo is any other (`russia`, `iran`, ...) | `Reverse-<CODE><variant_suffix>`: `Reverse-RU`, `Reverse-RU-xHTTP` | `<tag>_REVERSE_<CODE>`: `VLESS_TCP_REALITY_REVERSE_RU` |
| exclusive | it is in `vpn_server_remnawave_config_profiles_exclusive_group` (`vps_exclusive`) | the one its `remna_node_panel_exclusive_profile` names, out of the panel's `vpn_server_remnawave_config_profiles_exclusive`: `Xenus-team` | `<tag>_<inbound_suffix>`: `VLESS_TCP_REALITY_XENUS` |

`<CODE>` is the geo's region code upper-cased (`vpn_deployments_region_codes`:
`russia` -> `RU`); the location naming is `vpn_server_remnawave_config_profiles_location`.
A node of the exclusive group naming no profile, or one its panel does not
declare, fails the run.

The global variants are always published. Location and exclusive variants are
published for protocols their related nodes serve **or their usable, planned
chain entries need**. A TCP-only Russian exit therefore still gets
`Reverse-RU-xHTTP` when reached through an xHTTP global entry, just as an
exclusive exit gets its xHTTP variant. Variants
are retired once neither nodes nor chains need them
(`vpn_server_remnawave_config_profiles_prune: delete`).
Retiring runs after the nodes and hosts stages, and skips a profile any node
the inventory still produces activates; a role's node the inventory no longer
produces does not hold it.

### Base profiles

Each item of `vpn_server_remnawave_config_profiles_base` is
`{protocol, name, variant_suffix, inbounds, config (optional)}`, one per
protocol. The rest of every profile comes from the ordered
`vpn_server_remnawave_config_profiles_composition` fragments its selectors pick
(see [Configuration composition](#configuration-composition)), followed by
per-protocol `config` overrides. The config repeats nothing the inventory holds:

| Part | Taken from |
| --- | --- |
| `serverNames` of the REALITY inbounds | `vpn_server_remnawave_server_names`: every domain the panel's nodes declare plus every planned outbound address; the model warns when a host or outbound address is missing from it |
| `privateKey` | filled in by the role per final inbound tag, from `vpn_server_remnawave_inbounds_private_keys` of the panel's host_vars: `specific` of the tag, else of the base tag it derives from, else `common` |
| `outbounds`, `routing.rules`, `routing.balancers` | `{snippet: ...}` references named by `vpn_server_remnawave_snippets_key_*` |
| `log`, `sniffing`, REALITY `target` | `vpn_server_remnawave_config_profiles_log`, `_sniffing`, `_reality_target` |

A profile is found in the panel by the tag of its inbound, and failing that by
its **name** - never by id. The panel keeps inbound tags unique across
profiles, so:

- a profile holding the inbound is updated, and renamed when its name differs;
- otherwise a profile of that name is updated, its config replaced;
- otherwise the profile is created.

**Never change the inbound tag of a live profile** (a base tag, an
`inbound_suffix`, the location naming): the panel deletes the old inbound, which
takes it out of every internal squad and detaches every host from it.

The config is authoritative: what the panel's profile had is replaced, except
the inbounds' `settings.clients`, which the panel manages. Profiles carry the
tags and follow the adopt rules of hosts and nodes - a profile without the
primary tags is left out and reported unless
`vpn_server_remnawave_config_profiles_adopt_untagged` is true.

The panel reserves the name **`Default-Profile`**: a profile of that name can
be updated and adopted, but not created. That is why pruning and cleaning
never delete a profile named in `vpn_server_remnawave_config_profiles_protected`,
nor one a node still activates.

Run the config profiles stage after the snippets, which the profiles embed,
and before the squads, nodes and hosts, which take up the profiles' inbounds.

### Configuration composition

`vpn_server_remnawave_config_profiles_composition` is the single ordered list
assembling each profile's config. Every named fragment contributes a normal
Xray `config` mapping and may select profiles or declare whole snippets:

```yaml
vpn_server_remnawave_config_profiles_composition:
  - name: defaults
    config:
      log: {loglevel: warning}
      outbounds: [{snippet: outbounds_default_prod_1}]
      routing:
        rules: [{snippet: rules_default_prod_1}]
  - name: warp
    profiles: {geo: global}   # Default-* and global-geo exclusive profiles
    snippets:
      - {name: outbounds_warp_prod_1, snippet: "{{ ... }}"}
      - {name: rules_warp_prod_1, snippet: "{{ ... }}"}
    config:
      outbounds: [{snippet: outbounds_warp_prod_1}]
      routing:
        rules: [{snippet: rules_warp_prod_1}]
  - name: chains
    config:
      outbounds: [{snippet: outbounds_all_prod_1}]
      routing:
        rules: [{snippet: rules_all_prod_1}]
        balancers: [{snippet: balancers_all_prod_1}]
```

Nested mappings merge, **lists concatenate in declaration order**, and later
matching scalar values replace earlier ones. Thus global-geo profiles have
`rules_default_prod_1 → rules_warp_prod_1 → rules_all_prod_1`; location profiles
without WARP have `rules_default_prod_1 → rules_all_prod_1`. WARP's domain
rules additionally match only **unmarked (route 0) or direct-host traffic**
(`vlessRoute: "0,2"` with the default direct route). Explicit chain routes
bypass these rules; `rules_all` decides what of them goes on to the next hop
(see [User types and local traffic](#user-types-and-local-traffic)). Private-network blocks still come first. Reorder
fragments to change precedence; no insertion indexes are needed.

Snippet names belong to a panel-wide catalog, **not a panel-wide routing
table**. A node evaluates only rules embedded in its active Config Profile.
The WARP fragment selects its rule and outbound together: non-global profiles
embed **neither**. Direct hosts on `Reverse-RU` may therefore keep route ID `2`
without matching `rules_warp_prod_1`. Verification expands each profile's
snippets and rejects any rule whose outbound/balancer is absent from that
same profile, including a stray WARP rule without its outbound.

The base profile's optional `config` is merged last, recursively, **replacing
lists** rather than appending, so protocol-specific overrides can replace a
section without discarding unrelated routing settings. Generated `inbounds`
always come from the base profile, not composition fragments.

Whole snippet definitions (`snippets: [{name, snippet}]`) live next to their
references and are written once by the snippets stage, regardless of selectors.
Repeated identical definitions are deduplicated; conflicting definitions fail
before any writes. Generated/merged `rules_all` and `outbounds_all` remain the
snippets stage's responsibility and are only referenced by the composition.
`vpn_server_remnawave_snippets_whole` remains available for standalone snippets.

A fragment may also specify `inbounds: [VLESS_TCP_REALITY]` to scope its inline
`config.routing.rules` to the profile's derived inbound tags. Profiles with no
matching inbound skip that fragment. Scoped rules must be inline: a snippet
reference cannot carry an `inboundTag`.

A `profiles` selector is a mapping of `kind` (`global`, `location`, `exclusive`),
`geo` (`global`, `russia`, ...), `scope` (`global`, `RU`, `Xenus-team`, ...),
`protocol` and `profile` (a name), each a value or a list: every key given has
to match, any value of a key may. Omitting the selector or using `{}` picks
every profile; a list of selectors picks what any of them picks.

**Migration:** `vpn_server_remnawave_config_profiles_common` and
`vpn_server_remnawave_config_profiles_addons` are replaced by composition.
Move common config into a fragment applying to all profiles; move each former
addon into a named fragment, put its Xray fields inside `config` (`rules` and
`balancers` under `config.routing`), and keep its selector/snippet definitions.
Place the fragments in the required precedence order. Old variables fail with
migration guidance rather than silently losing config.

### Internal squads

A user reaches an inbound only through an internal squad, and a new profile's
inbounds are in none. `vpn_server_remnawave_internal_squads_inbounds` grants the
squads named in it the inbounds of the profiles a selector picks:

```yaml
vpn_server_remnawave_internal_squads_inbounds:
  - {squad: Default-Squad, profiles: {kind: global}}
  - {squad: Reverse-proxy, profiles: {kind: location, geo: russia}}
  - {squad: Xenus-team,    profiles: {scope: Xenus-team}}
```

The `squads` stage runs between the config profiles and the nodes, so the
squads hold an inbound before any node switches to it. These squads are made
by hand and hold the users, so it only adds: no inbound is taken out of a
squad, a squad missing from the panel is created with the inbounds granted,
and tags are left alone. The [tier squads](#tiers) are the role's own and
follow the inventory exactly.

A chain host is attached to its exit's scope, but the client dials the
**entry**, which runs its own profile and carries only the users of the squads
holding one of *its* inbounds. So the model also grants every squad the
inbounds of the entries its chains go through (`transit_profiles` in
`squad_grants`): Default-Squad gets `Reverse-RU`'s for `🇩🇪 EU-1 | by 🇷🇺 RU-1`,
Reverse-proxy gets `Default-Profile`'s for `🇷🇺 RU-1 | by 🇩🇪 EU-1`, an exclusive
squad gets the entries of its exit's chains. Without it a client is shown the
chain, completes the REALITY handshake at the entry and is refused there
(`invalid request user id` in the node's access log; Xray clients show `n/a`);
`verify` reports a squad shown a chain host that its entry node does not let in.

Transit must not widen what a squad is shown, so hosts name their audience -
the squads granted a profile of the exit's scope - with
`internal_squads: allow_only`: every chain and relation host, and the direct
hosts of location and exclusive exits. Only the direct hosts of global exits
are shown to every holder of their inbound.

The direct hosts of an exclusive exit are on its own inbound, which only its
squads hold. Its chain hosts use the exclusive variant matching the entry's
transport, and are shown only to squads granted the exit's primary profile
(`internal_squads: allow_only`). Grant the whole exclusive scope to its squad
(`profiles: {scope: Xenus-team}`) to include both TCP and xHTTP inbounds. The
entry node's active profile is not necessarily the host's subscription profile.

### Tiers

Tiers sell nodes in levels. They are declared once, for everything that uses
them, in `group_vars/all/0_defaults/tiers.yaml` - nothing there is about
Remnawave, so a bot selling them reads the same list:

```yaml
vpn_tiers:                  # every tier needs a level; list order is free
  - {name: basic, level: 11, title: Basic}
  - {name: plus,  level: 12, title: Plus}
  - {name: pro,   level: 13, title: Pro}
  - {name: ultra, level: 14, title: Ultra}
vpn_node_tiers_defaults:    # what a node not saying otherwise is for
  allow: []                 # nothing in particular: every tier
  deny: []
```

A tier's `level` is how strong it is: a tier **covers** itself and every tier
of a lower level, and reaches every node they reach - `15` covers `14`, `13`
... `1`. The named tiers start at `11`, leaving `10` and below for tiers to
come; they count like any other. Tiers may share a level, for tiers of their
own purpose (a matrix: `plus` and `gaming` both at 12): they cover the same
lower tiers, but not each other, and both are covered by every stronger
tier. No tier is special - Ultra covers the others only for being the
highest. The exclusive config profiles are no tier's.

A node says which tiers it is for in its host_vars, `vpn_node_tiers`, whose
keys replace the defaults'. It **admits** tiers - by name (`allow`), by level
(`min_level`: this level and above, `max_level`: up to it, both included) -
and is reached by every tier covering an admitted one, less the tiers `deny`
names (exactly those, whatever the rest says). Admitting nothing in
particular admits every tier.

| `vpn_node_tiers` | Reached by |
| --- | --- |
| (none) | basic, plus, pro, ultra |
| `{allow: [pro]}` or `{min_level: 13}` | pro, ultra |
| `{deny: [basic, plus]}` | pro, ultra |
| `{max_level: 12}` | basic, plus, pro, ultra (pro and ultra cover what it admits) |
| `{allow: [ultra]}` | ultra |
| `{deny: [pro]}` | basic, plus, ultra |
| `{allow: [pro], deny: [ultra]}` | pro |
| `{allow: [gaming]}`, gaming at 12 | gaming, pro, ultra - not plus, of the same level |

A node no tier reaches is refused. Nodes behind one domain must be reached by
the same tiers.

In the panel (`group_vars/vpn_server_remnawave/tiers.yaml`):

- **Inbounds.** A squad grants inbounds, not nodes, so a node's tiers choose
  the inbound it activates. Every profile holds its base inbounds for all
  tiers under the tags they always had, and a copy of them for every other
  tier set its nodes need, named by the set
  (`vpn_server_remnawave_tiers_inbound_suffix`, `TIER_{tiers}`): one tier for
  that tier and every tier covering it, `ONLY` and every tier for any other
  set.

  | Node of | For | Activates |
  | --- | --- | --- |
  | `Default-Profile` | every tier | `VLESS_TCP_REALITY` |
  | `Default-Profile` | pro, ultra | `VLESS_TCP_REALITY_TIER_PRO` |
  | `Reverse-RU` | plus, pro, ultra | `VLESS_TCP_REALITY_REVERSE_RU_TIER_PLUS` |
  | `Reverse-RU` | basic, plus, ultra | `VLESS_TCP_REALITY_REVERSE_RU_TIER_ONLY_BASIC_PLUS_ULTRA` |
  | `Default-Profile` | pro | `VLESS_TCP_REALITY_TIER_ONLY_PRO` |

  The copies share their port: the panel hands a node only the inbounds it
  activates (`leaveInbounds` of the node config). Tier names have no
  underscore, so one name after `TIER_` always means "and every tier
  covering it" and these tags cannot collide with each other; one spelling a
  scope suffix (an exclusive `inbound_suffix: TIER_PRO`) is refused.
- **Squads, in lines.** A squad of a tier holds every inbound whose tier set
  contains the tier - with every node on the defaults, all of them. The tiers
  come in lines, sold apart, every squad with its tier's level:

  | Line | Squads | Profiles | Tag |
  | --- | --- | --- | --- |
  | global | `Basic` ... `Ultra` (`vpn_server_remnawave_tiers_squad_name`, `{title}`) | `vpn_server_remnawave_tiers_profiles`: `Default-Profile`, `Default-xHTTP` | `TIER:BASIC` |
  | reverse, per location | `Basic-Reverse-RU` ... (`vpn_tiers_reverse.title`, `{title}-Reverse-{code}`) | that location's: `Reverse-RU`, `Reverse-RU-xHTTP` | `TIER:BASIC:REVERSE_RU` |

  A reverse line exists for every censored location some node of the panel
  is in, and no other: a node's location is its censorship geo, from its
  `country_code` (hostname) through `group_vars/all/0_defaults/regions.yaml`,
  the same that puts it on `Reverse-RU`. Nodes in Russia only give the
  `-Reverse-RU` line alone; a node in Iran adds `-Reverse-IR`. Exclusive
  profiles stay with their own squads, unless `exclusive` is added to
  `vpn_server_remnawave_tiers_profiles`. `vpn_tiers_reverse.enabled: false`
  drops the reverse lines.
- **Hosts follow by themselves.** A direct host is attached to its node's
  tier inbound, so it is in the subscriptions of exactly the tiers holding it.
  A chain or relation host stays on its exit scope's base inbound and is
  shown (`allow_only`) to the tiers reaching **both** nodes a client meets -
  the entry it dials and the exit it leaves at - besides the squads of
  `vpn_server_remnawave_internal_squads_inbounds` granted that scope.
- **Entries.** Squads shown a chain are let in at its entry with the
  inbounds the entry activates (its tier set's), as before
  ([Internal squads](#internal-squads)): `Basic` gets `Reverse-RU`'s for
  `🇩🇪 EU-1 | by 🇷🇺 RU-1`, `Basic-Reverse-RU` gets `Default-Profile`'s for
  `🇷🇺 RU-1 | by 🇩🇪 EU-1`. That must not sell a line the other's hosts: the
  Russian hosts are `allow_only` anyway, and a global exit's direct host
  `exclude`s the tier squads holding its inbound only to enter chains there.
  Remnawave shows a host when *any* squad of a user holds its inbound and
  passes the filter, so someone in both lines still sees it.

Unlike the squads made by hand, the tier squads are the role's: they carry
the primary tags and `TIER:<NAME>`, and the squads stage

- creates them, and takes over a squad of that name made by hand (tagging it);
- sets their inbounds **exactly** - verify reports an inbound a tier squad
  holds beyond its tier's;
- renames them in place when their name changes (found by `TIER:<NAME>`),
  members and all;
- retires the role's tier squads of a tier no longer declared, or of a
  location without nodes any more, as
  `vpn_server_remnawave_tiers_squads_prune` says: `delete_empty` (default)
  deletes those without members and reports the others, `delete` deletes them
  anyway, `ignore` leaves them.

A user's tier is the squad they are in; putting users in squads is up to
whatever sells the tiers. To give everyone the strongest tier once, when tiers
are introduced:

```sh
ansible-playbook -i inventory/production.yml playbooks/anti_censorship/server/remnawave_generate_squads.yaml \
  -e vpn_server_remnawave_tiers_assign_all_users=ultra
```

which queues the panel's bulk action adding every user to Ultra (users keep
their other squads), only while the squad has fewer members than the panel has
users. The service user, which chain outbounds log in as, must reach every
node a chain outbound dials; in Ultra, or a squad made by hand holding the
same, it does.

**Rollout.** With every node on the defaults, no inbound or node changes:
the run creates the tier squads (four global, four per location), adds them
to the `allow_only` lists of the chain, relation and non-global direct hosts,
and the reverse squads let in at global entries to the `exclude` lists of
those entries' direct hosts. A node then narrowed to fewer tiers
moves to its tier inbound in one run - the squads stage grants it before the
nodes stage switches the node. `vpn_server_remnawave_tiers: []` turns tiers
off, leaving the setup exactly as it was without them.

Route ids
---------

A route id is an **action**: what the node receiving it does with the traffic
- the next hop it hands it to (or the balanced next hops), the route it hands
over with it, and whether it splits off local traffic first. The rules
snippet is one catalog in every profile, so an id must mean the same on every
node, which it does by being the action itself.

The chained exits keep the ids they always had: the n-th chained exit of
`vpn_server_remnawave_snippets_outbounds_plan` (region, protocol, domain
index) is `vpn_server_remnawave_hosts_vless_route_id_base` + n, whenever an
entry without a hop tail reaches it. Ids hops add follow, in the order hosts
are generated. Adding, removing or hiding a node can therefore renumber them;
the hosts stage reports every host whose id changes, since a client keeps the
old id until its subscription refreshes. Anything outside this repo that
hardcodes an id will not follow.

Direct hosts of an exit without a hidden node behind it carry
`vpn_server_remnawave_hosts_vless_route_id_direct`; one with a hidden node
carries the id of its first action.

Every chain outbound hands the route on in the service user's UUID: the
panel writes a host's route id into its clients' UUIDs (bytes 6-7, the third
group), Xray routes by those bytes (`vlessRoute`) and ignores them when it
looks the user up. So an outbound authenticating as the service user with
another third group still reaches the next node, telling it what to do next
(`remnawave_route_uuid`). The last hop hands over route `0`: the node it
reaches is the exit. Before hops the outbounds kept the service user's own
UUID, a random v4 one, so traffic reaching an exit carried route `0x4xxx` and
the WARP rule's `vlessRoute: "0,2"` never matched it; now it does.

Hops between nodes
------------------

A node can take traffic from other nodes instead of, or besides, from
clients: `remna_node_hops` in its host_vars
(`host_vars/<node>/vpn_node/remna.yaml`), defaults in
`group_vars/vpn_node/remna.yaml` (`remna_node_hops_defaults`).

```yaml
remna_node_hops:
  from:                       # the Ansible hosts this node takes traffic from
    - play2go-de-7            # a hostname, or
    - host: kimaro-de-11      # {host, hidden, show_entry}
      hidden: false
  hidden: true                # what a relation without `hidden` is
  publish_direct: false       # keep this node's own hosts as well
  egress:                     # a second address of this machine, node side:
    interface: ens4           # see roles/install_vpn_caddy_remna
    family: ipv4
```

**Hidden** (the default): the node carries on whatever its upstream would
send out itself, and is not published. `EU-2` with `from: [EU-1]` makes the
host `EU-1` exit at EU-2; `EU-1 | by RU-1` goes RU-1 > EU-1 > EU-2; with
`RU-2` hidden behind `RU-1` too, it goes RU-1 > RU-2 > EU-1 > EU-2. A hidden
relation hangs off the Ansible host, so every domain of the upstream - its
exit and its chain entry - continues into the hidden node. Several upstreams
(fan-in) share it; several hidden nodes behind one upstream (fan-out) are
balanced, see below.

**Visible** (`hidden: false`): the relation publishes `D | by U`, entered
through U's chain domain. D has no direct host of its own, and is no exit of
automatic chains, unless it says `publish_direct: true`; U keeps exiting its
own traffic. With `show_entry: false` (per relation, or as the node's
default) the host is published under D's name alone - `🇫🇷 EU-6` instead of
`🇫🇷 EU-6 | by 🇳🇱 EU-4` - so the node dialed is not named; a node can have one
such relation only, as remarks are unique. Between two global nodes, U is
named by its own exit, as clients know it, rather than by its number among
the chain entries, and without its egress suffix (below): `🇫🇷 EU-6 | by 🇳🇱
EU-7`. A label of U's chain domain in `vpn_server_remnawave_hosts_labels`
still wins.

**IPv4 in, IPv6 out.** A node whose `egress.family` is `ipv6` exits its own
traffic over IPv6 and is named so: `🇳🇱 EU-7 (IPv6)`
(`vpn_server_remnawave_hosts_remark_egress_suffix`; a name from
`vpn_server_remnawave_hosts_labels` stays as written). It is no automatic
chain entry, but it may be the upstream of relations: its egress routes IPv4
to the nodes naming it in `from`, and to nothing else. Together:

```yaml
# host_vars/netrum-nl-5/...            # host_vars/inet-fr-1/...
remna_node_hops:                       remna_node_hops:
  egress:                                from:
    interface: ens3                        - host: netrum-nl-5
    family: ipv6                             hidden: false
```

publishes `🇳🇱 EU-7 (IPv6)` (in over IPv4, out over IPv6 at netrum-nl-5) and
`🇫🇷 EU-6 | by 🇳🇱 EU-7` (dialed at netrum-nl-5, out at inet-fr-1), and
nothing dialing inet-fr-1 itself.

Refused, with the hosts named: a cycle of relations (`play2go-de-7 →
senko-de-5 → play2go-de-7`), a hidden relation across censorship geos (it
would change the user type mid-path; chain across geos with `hidden: false`),
a hidden relation into an exclusive node from outside its profile (shared
users would exit there), a host naming itself (a second address of the same
machine is `egress`), a host that is no node of this panel, nodes behind one
domain declaring different relations, a visible upstream without exactly one
chain domain, and an `egress.family: ipv6` node that would forward to a node
not naming it in `from` (node domains have IPv4 records only, and its IPv4
is open to those nodes alone). An automatic pair whose two tails
share a node is skipped with a warning.

### User types and local traffic

Who a host is for follows from where its path ends:

| User type | Path ends at | Local traffic (`vpn_server_remnawave_routing_local_traffic`) | Other traffic |
| --- | --- | --- | --- |
| default | a global or exclusive node | WARP of the **last node of the path inside the censored geo**; on a path without one, WARP of the exit | the next hop, then DIRECT at the exit |
| reverse, chain or relation | a node of a censored geo, entered from a global node | the next hop, then DIRECT at the censored node, with its VPS address | leaves at the **last global node of the path**: DIRECT, or its WARP for `vpn_server_remnawave_routing_warp_domains` |
| reverse, direct host | a node of a censored geo (`Reverse-<CODE>`) | DIRECT at that node, with its VPS address | DIRECT at that node too (full internet) |

- The default users' rule sits in `rules_all` on the ids of the actions that
  leave the geo (`local: russia` in the model's routes), so it fires only on
  that node. The exit-side rule is in `rules_warp` (global profiles,
  `vlessRoute` 0 and the direct id).
- Reverse chains are split in `rules_all` too, on the ids of the actions that
  enter the geo (`inward: russia` in the model's routes): `RU-1 | by EU-1`
  sends Russian traffic on to RU-1, and the rest leaves at EU-1. So a client's
  ping probe of such a host measures the global node, not the Russian leg. A
  geo without lists cannot be split: all its traffic goes there, with a
  warning.
- At the censored exit reverse users need no rule: their traffic (`vlessRoute`
  0 from the hop before, the direct id from clients) matches nothing and
  leaves through the first outbound, DIRECT. So a direct host in Russia
  reaches the whole internet.
- `geoip` in these rules only sees IP literals, so a site hosted in Russia
  under a foreign domain in no list is not local: the users' route
  matches by itself first, so Xray never resolves for it (which also keeps
  their DNS off the Russian node).
- The names must exist in the dat files of the node image (the Xray
  release's v2fly lists): there is no `geosite:ru`; `geosite:category-ru`
  covers the `.ru`, `.su` and `.рф` TLDs and Russian services.

### Fan-out

A node several hidden nodes take traffic from hands each action to a
`leastPing` balancer over the outbounds to them, written **inline** into the
profiles that node activates - rule, balancer and `observatory` together, so
no profile ever names a balancer it lacks. Only that node receives the
balancer's route id, but every node activating that profile probes. The
probe follows the whole rest of each path; a profile balancing paths that end
in a censored geo uses that geo's probe when one is set, else the global one
(`vpn_server_remnawave_hosts_hops_observatory`).

### Writing order

`rules_all` is written by the snippets stage **without being synced** into the
profiles, and synced after the config profiles stage: its rules may name the
WARP outbound or inline balancers that the profiles only get then, and a
profile taking a rule naming a balancer it lacks stops Xray on its nodes. A
run without the config profiles stage checks every profile embedding the
snippet first (`remnawave_dangling`) and refuses to sync when anything would
dangle.

With `vpn_server_remnawave_xray_test: true`, every generated profile, its
snippets expanded, goes through `xray run -test` of
`vpn_server_remnawave_xray_test_image` on the controller (Docker needed)
before anything is written: an unknown geosite name or a dangling reference
fails the run instead of every node of a profile.

### Without hops

An inventory without `remna_node_hops` gets the hosts, remarks, route ids,
outbound tags, profiles and squad grants it had before hops existed
(`tests/fixtures/legacy_snapshot.json`); only the routing above is new. The
same 2-hop setups can also be written explicitly, as visible relations with
`publish_direct: true`.

Tags: what the role owns
------------------------

Every host the role publishes carries every tag of
`vpn_server_remnawave_tags`. Tags are authoritative, so a tag added by hand to
such a host is removed on the next run. The tags marked `primary_filter: true`
are how the role recognises its own hosts:

```yaml
vpn_server_remnawave_tags:
  - value: "MANAGED_BY:ANSIBLE"
    primary_filter: true
  - value: "ENVIRONMENT:{{ inventory_file | basename | splitext | first | upper }}"
    primary_filter: true
```

With several primary tags a host is the role's only when it carries all of
them, so above, a run with `staging.yml` never touches the hosts a run with
`production.yml` published on the same panel, and the other way round.

- The panel is read through `kenyawest.remnawave.remnawave` with only
  `remnawave_gather` set, and its hosts are split into the ones carrying
  **all** primary tags and the rest.
- Only the former are retired when the inventory stops producing them
  (`vpn_server_remnawave_hosts_prune`), and cleaned by
  `remnawave_clean_hosts.yaml`.
- A generated host whose remark belongs to a host *without* the primary tags
  is not published, and is reported. Set
  `vpn_server_remnawave_hosts_adopt_untagged: true` to take such hosts over
  and tag them - once is enough to adopt hosts published before the tags
  existed (for example ones tagged `ANSIBLE_MANAGED`).

The tags are checked before anything is sent: at most 10 distinct tags of up
to 36 characters of `A-Z`, `0-9`, `_` and `:`, at least one of them primary.

The role owns the outbounds and rules snippets whole: each run replaces their
contents with what the inventory produces, so an outbound or rule added to
them by hand is gone after the next run. Put hand-written routing in a snippet
of its own and embed it through the profile composition instead. The snippets
of `vpn_server_remnawave_snippets_whole` - the balancers and the defaults - are
written exactly as the inventory builds them too.

New hosts are disabled
----------------------

A host the panel does not have yet is created disabled - `isDisabled` is part
of the create request, so it never carries traffic before it is reviewed.
What happens afterwards is `vpn_server_remnawave_hosts_publish_state`:

| Value | New host | Existing host |
| --- | --- | --- |
| `present` (default) | created disabled | switch left as the panel has it, so a host enabled by hand stays enabled |
| `disabled` | created disabled | disabled again on every run |
| `enabled` | created enabled | enabled again on every run |

Cleaning
--------

`playbooks/anti_censorship/server/remnawave_clean_hosts.yaml` (`tasks_from:
clean_hosts`) lists every host of the panel carrying all the primary tags,
asks for `yes`, and deletes them. Hosts without the primary tags are never
touched.

```sh
ansible-playbook -i inventory/production.yml playbooks/anti_censorship/server/remnawave_clean_hosts.yaml
  # -e vpn_server_remnawave_hosts_clean_state=disabled   disable instead of delete
  # -e vpn_server_remnawave_hosts_clean_confirm=true     do not ask
```

`remnawave_clean_nodes.yaml` (`tasks_from: clean_nodes`) does the same for
nodes, with `vpn_server_remnawave_nodes_clean_state` and
`vpn_server_remnawave_nodes_clean_confirm`.

`remnawave_clean_config_profiles.yaml` (`tasks_from: clean_config_profiles`)
deletes the primary-tagged config profiles, with
`vpn_server_remnawave_config_profiles_clean_confirm`. It keeps, and lists,
the ones a node still activates and the protected ones.

`--check` lists what would be cleaned without asking.

Verifying
---------

The `verify` stage (`remnawave_verify.yaml`, and the end of every
`remnawave_generate_all.yaml` run) reads the panel back and follows what it
holds the way a client is routed, writing nothing:

- every managed host's route id leads, through the rule of that id (the
  rules snippet or a balancing profile's inline rules), the outbound or the
  balanced outbounds it names and the route each hands over in its UUID, hop
  by hop to route 0, along exactly the paths of the model
  (`🇰🇿 AS-1 | by 🇷🇺 RU-1` must reach `net-asia-2`); a host served by its
  own node carries `vpn_server_remnawave_hosts_vless_route_id_direct`;
- the rules snippet is the model's, the observatory and inline balancers and
  rules of every profile are the model's, two rules matching on a route alone
  never send it to different places, and every chain outbound authenticates
  as one user - with `vpn_server_remnawave_service_user_name` set, the
  service user, whose squads must hold an inbound of every node a chain
  outbound dials;
- every host is attached to the profile and inbound of the model, and shown to
  the squads of the model;
- the nodes a host binds to exist and activate its inbound (direct) or a
  transport/REALITY-compatible inbound (chain);
- every generated profile holds its inbounds and embeds exactly the snippets
  of the model, in order - a fragment where it was not selected is a problem;
- embedded rules target outbounds/balancers present in the same profile after
  snippet expansion; an outbound existing elsewhere in the panel is not enough;
- every node activates the profile of its scope and protocol;
- every granted squad holds its inbounds, and a tier squad no others;
- the balancers select outbounds that exist.

**Problems** are what would misroute or drop traffic - a route id without a
rule, a rule reaching the wrong exit, a node not activating a host's inbound,
a host the inventory no longer produces but still enabled - and fail the play
unless `vpn_server_remnawave_verify_fail` is false. **Notes** are harmless:
a stale host already disabled (with where its old route id now leads, since
route ids are renumbered), a rule no host uses, a host left out for a
hand-made one of the same remark.

In `--check` the panel has not been written, so the report shows what the
run would fix and nothing fails.

Requirements
------------

- The `kenyawest.remnawave` collection, version 1.2.1 or newer - the panel is
  read through the `remnawave_gather` of its role, and hosts are published,
  retired and cleaned in one `kenyawest.remnawave.hosts` task each. Install it
  with `ansible-galaxy collection install -r roles/requirements.yaml`.
- Network access from the controller to the panel: every Remnawave task is
  delegated to `localhost`, so nothing goes over SSH to the panel host, which
  only lends its variables.
- The `kwtoolset/resolve_host_relations` role of this repository.
- Nodes in `vpn_server_remnawave_hosts_node_group` with `host_relations`
  resolving to the panel and `domains_keys.remna_node` entries typed from
  `vpn_deployment_domain_prefix`.
- In the panel host's `host_vars`: `domains_keys.remnawave`,
  `vpn_server_remnawave_api_token`, and for the snippets `service_user_id` and
  `vpn_server_remnawave_xray_reality_password` (generated by `setup/server`).
- The internal squads named in `vpn_server_remnawave_internal_squads_inbounds`,
  made in the panel by hand (created empty when missing). The tier squads are
  made by the role.
- The nodes registered in the panel - by `remnawave_generate_nodes.yaml`, or
  by hand. A host is bound to the node named after its inventory hostname;
  set `remna_node_name_in_panel` in a node's host_vars when the panel calls it
  something else.
  `vpn_server_remnawave_hosts_chain_bind_nodes: none` leaves the *chain*
  hosts unbound, so they are served from every node; a direct host is always
  bound to the nodes behind its own domain.

Role Variables
--------------

Defaults are in `defaults/main.yml`; override them in
`inventory/group_vars/vpn_server_remnawave/`, or per panel in its `host_vars`.

### Panel

| Variable | Default | Meaning |
| --- | --- | --- |
| `vpn_server_remnawave_access_mode` | `api_token` | `caddy_custom_path` also sends the Caddy `X-Api-Key` |
| `vpn_server_remnawave_panel_url` | `https://{{ domains_keys.remnawave }}` | URL of the panel of this host |
| `vpn_server_remnawave_panel_validate_certs` | `true` | Whether TLS certificates are validated |
| `vpn_server_remnawave_panel_timeout` | `30` | Per-request timeout in seconds |
| `vpn_server_remnawave_tags` | `[{value: MANAGED_BY:ANSIBLE, primary_filter: true}]` | Tags put on what the role creates; the primary ones mark what it owns |
| `vpn_server_remnawave_generate_stages` | `[snippets, config_profiles, squads, nodes, hosts, verify]` | Which parts this run generates, in dependency order; `verify` writes nothing |
| `vpn_server_remnawave_verify_fail` | `true` | Whether a problem found by `verify` fails the play (never in `--check`) |

### Config profiles

Overrides and the profile composition are in
`group_vars/vpn_server_remnawave/config_profiles.yaml`; defaults are in
`defaults/main.yml`:

| Variable | Default | Meaning |
| --- | --- | --- |
| `vpn_server_remnawave_config_profiles_base` | the two below | One base profile per protocol, as `{protocol, name, variant_suffix, inbounds, config}` |
| `vpn_server_remnawave_config_profiles_composition` | defaults, warp_outbound, warp, chains | Ordered named config fragments with profile selectors and whole snippet definitions |
| `vpn_server_remnawave_config_profiles_location` | `{name: Reverse-{code}, inbound_suffix: REVERSE_{code}}` | Naming of a location's variant |
| `vpn_server_remnawave_config_profiles_exclusive` | `[]` | The panel's exclusive profiles, as `{name, inbound_suffix}` (its host_vars) |
| `vpn_server_remnawave_config_profiles_exclusive_group` | `vps_exclusive` | Group whose nodes are published on an exclusive profile |
| `vpn_server_remnawave_internal_squads_inbounds` | | Squads granted the inbounds of the profiles a selector picks |
| `vpn_server_remnawave_config_profiles_adopt_untagged` | `false` | Whether a generated profile may take over a profile holding its inbound or name without the primary tags |
| `vpn_server_remnawave_config_profiles_prune` | `delete` (role: `ignore`) | What to do with primary-tagged profiles the inventory no longer produces: `ignore`, `delete` |
| `vpn_server_remnawave_config_profiles_protected` | `[Default-Profile]` | Names never deleted by pruning or cleaning |
| `vpn_server_remnawave_config_profiles_clean_confirm` | `false` | Skip the confirmation prompt |
| `vpn_server_remnawave_config_profiles_reality_target` | `caddy:443` | REALITY `target` of the inbounds |

| Base profile | `protocol` | Inbound | Transport | `variant_suffix` |
| --- | --- | --- | --- | --- |
| `Default-Profile` | `vless-reality-tcp` | `VLESS_TCP_REALITY` | raw | |
| `Default-xHTTP` | `vless-reality-xhttp` | `VLESS_REALITY_XHTTP` | xhttp | `-xHTTP` |

### Tiers

In `group_vars/all/0_defaults/tiers.yaml` (`vpn_tiers`, `vpn_node_tiers_defaults`),
a node's host_vars (`vpn_node_tiers`); the panel's `vpn_server_remnawave_tiers*`
default in `defaults/main.yml` and are overridden in
`group_vars/vpn_server_remnawave/tiers.yaml`; see [Tiers](#tiers):

| Variable | Default | Meaning |
| --- | --- | --- |
| `vpn_tiers` | basic 11, plus 12, pro 13, ultra 14 | Tiers as `{name, level, title, description, plans}`; a tier covers every tier of a lower level. `plans` is for the bots that sell the tier, the panel ignores it |
| `vpn_node_tiers_defaults` | `{allow: [], deny: []}` | The tiers of a node that does not set `vpn_node_tiers`: every tier |
| `vpn_node_tiers` | | A node's own `{allow, min_level, max_level, deny}` |
| `vpn_server_remnawave_tiers` | `{{ vpn_tiers }}` (role: `[]`) | The tiers of the panel; empty turns tiers off |
| `vpn_server_remnawave_tiers_squad_name` | `{title}` | A tier's internal squad, from `{name}` and `{title}` |
| `vpn_tiers_reverse` | `{enabled: true, title: '{title}-Reverse-{code}'}` | Reverse lines per location: whether, and their squads' names (`{name}`, `{title}`, `{code}`, `{geo}`) |
| `vpn_server_remnawave_tiers_profiles` | `{kind: [global]}` | The profiles whose inbounds the global line gets |
| `vpn_server_remnawave_tiers_reverse` | `{{ vpn_tiers_reverse.enabled }}` (role: `true`) | A reverse line per location of the nodes |
| `vpn_server_remnawave_tiers_reverse_squad_name` | `{{ vpn_tiers_reverse.title }}` | Squad name of a reverse line's tier |
| `vpn_server_remnawave_tiers_inbound_suffix` | `TIER_{tiers}` | Tag suffix of a tier set's inbounds |
| `vpn_server_remnawave_tiers_squads_prune` | `delete_empty` | Tier squads of a tier no longer declared: `ignore`, `delete_empty`, `delete` |
| `vpn_server_remnawave_tiers_assign_all_users` | `''` | A tier whose global-line squad every user is added to |

### Hops and local traffic

Routing locals in `group_vars/vpn_server_remnawave/routing_local.yaml`; host
hops default in `defaults/main.yml` and are overridden in
`group_vars/vpn_server_remnawave/hosts.yaml`; see
[Hops between nodes](#hops-between-nodes):

| Variable | Default | Meaning |
| --- | --- | --- |
| `vpn_server_remnawave_routing_local_traffic` | russia: `geosite:category-ru`, `geoip:ru` (role: none) | Per censored geo, `{domain, ip}` lists of its own sites |
| `vpn_server_remnawave_routing_local_outbound` | `out-warp-socks` | Where default users' local traffic leaves |
| `vpn_server_remnawave_routing_final_route_ids` | `0,2` | Route ids traffic reaches its exit with |
| `vpn_server_remnawave_hosts_hops_observatory` | global: gstatic | Per geo the balanced paths end in: `probeUrl`, `probeInterval`, `enableConcurrency` |
| `vpn_server_remnawave_hosts_hops_outbound_tag_prefix` | `out-hop` | Tags of outbounds handing a route other than 0 on |
| `vpn_server_remnawave_hosts_hops_balancer_tag_prefix` | `bal-hop` | Tags of fan-out balancers |
| `vpn_server_remnawave_service_user_name` | `''` | Username of the chain outbounds' user, checked by verify when set |
| `vpn_server_remnawave_xray_test` | `false` | Test every generated profile with the node image's Xray before writing |
| `vpn_server_remnawave_xray_test_image` | `remnawave/node:latest` | The image whose Xray tests them |

Node side, in a node's host_vars: `remna_node_hops` (`from`, `hidden`,
`publish_direct`, `egress`), defaults `remna_node_hops_defaults` in
`group_vars/vpn_node/remna.yaml`.

### Nodes

Panel side: defaults in `defaults/main.yml`, overrides in
`group_vars/vpn_server_remnawave/nodes.yaml`:

| Variable | Default | Meaning |
| --- | --- | --- |
| `vpn_server_remnawave_nodes_publish_state` | `present` | `present`, `disabled` or `enabled`, as for hosts |
| `vpn_server_remnawave_nodes_adopt_untagged` | `false` | Whether a generated node may take over a node of its name without the primary tags |
| `vpn_server_remnawave_nodes_prune` | `disable` | What to do with primary-tagged nodes the inventory no longer produces: `ignore`, `disable`, `delete` |
| `vpn_server_remnawave_nodes_clean_state` | `absent` | `absent` deletes the primary-tagged nodes, `disabled` switches them off |
| `vpn_server_remnawave_nodes_clean_confirm` | `false` | Skip the confirmation prompt |

Node side, in `group_vars/vpn_node/remna.yaml` or a node's host_vars:

| Variable | Default | Meaning |
| --- | --- | --- |
| `remna_node_name_in_panel` | `{{ inventory_hostname }}` | Name on the panel; hosts bind to it |
| `remna_node_panel_address` | `{{ ansible_host }}` | Address the panel reaches the node at |
| `remna_node_control_port` |  | Port the panel reaches the node at |
| `remna_node_panel_country_code` | `{{ country_code_upper }}` | Country shown in the panel |
| `remna_node_panel_inbounds` | `[]` | This node's inbounds, by base tag; empty activates every inbound of its profile |
| `remna_node_panel_exclusive_profile` | `''` | The exclusive profile of a node of `vps_exclusive` |

### Hosts

Defaults in `defaults/main.yml`; overrides in
`group_vars/vpn_server_remnawave/hosts.yaml`.

| Variable | Default | Meaning |
| --- | --- | --- |
| `vpn_server_remnawave_hosts_node_group` | `vpn_node` | Group the nodes are read from |
| `vpn_server_remnawave_hosts_node_relation_group` | `vpn_server_remnawave` | Relation group a node names its panel by |
| `vpn_server_remnawave_hosts_node_relation_component` | `remna` | Relation component a node names its panel by |
| `vpn_server_remnawave_hosts_node_manage_key` | `remna_node` | Key of `domains_keys` holding the node's domains |
| `..._domain_types_direct_filter` | `[net-location]` | Domain types a direct host is published on |
| `..._domain_types_specific_filter` | `[chain-location]` | Domain types a chain host is entered through |
| `vpn_server_remnawave_hosts_publish_state` | `present` | `present`, `disabled` or `enabled`, see [New hosts are disabled](#new-hosts-are-disabled) |
| `vpn_server_remnawave_hosts_adopt_untagged` | `false` | Whether a generated host may take over a host of its remark without the primary tags |
| `vpn_server_remnawave_hosts_prune` | `delete` | What to do with primary-tagged hosts the inventory no longer produces: `ignore`, `disable`, `delete` |
| `vpn_server_remnawave_hosts_port` | `443` | Port advertised to clients |
| `vpn_server_remnawave_hosts_fingerprint` | `firefox` | uTLS fingerprint |
| `vpn_server_remnawave_hosts_labels` | `{}` | Display names keyed by domain label, overriding the generated ones |
| `vpn_server_remnawave_hosts_remark_chain_separator` | `' \| by '` | Joins the two names of a chain host's remark |
| `vpn_server_remnawave_hosts_remark_exclusive_format` | `'{name} · {profile}'` | Remark of an exclusive profile's exit |
| `vpn_server_remnawave_hosts_order` | direct, hops, global chains, country chains | Order the hosts are shown in the panel, see [Host order](#host-order) |
| `vpn_server_remnawave_hosts_chain_bind_nodes` | `entry` | Which nodes a chain host binds to: `entry`, `exit`, `both`, `none` |
| `vpn_server_remnawave_final_mask` | both sides off | Generated ClientHello fragmentation for hosts and chain outbounds, see below |

`vpn_server_remnawave_final_mask` puts Xray `fragment` masks on every generated
host and every planned chain outbound, never on an inbound. Each side has an
`enabled` switch and a `tcp` list written as in Xray: `type: fragment` with
`packets`, `lengths`, `delays` and `maxSplit`. A number can be a range such as
`"6-10"`, from which Xray draws per connection, or `{pick: "6-10"}`, settled once
per domain and side from a hash, so it stays the same between runs. `aligned`, as
the first length of a stream mask, ends the first write right after the `tlshello`
mask's records. It can't work with a range there, so those use `pick`. A host
takes its picks from the address the client dials, so chain hosts through one
entry share them. Other keys, including `length`,
`delay` and `interval`, are refused rather than dropped by Xray unnoticed.
Turning `hosts` off clears the masks of the role's hosts.

Remarks identify hosts in the panel, so they are how the role finds its own
work again. A host is named `<flag> <REGION CODE>-<n>` - the flag of the
country its nodes are in, the short code of its region and its position
among the domains of that region:

| domain | country | remark |
| --- | --- | --- |
| `net-asia-2.123987465.xyz` | `KZ` | `🇰🇿 AS-1` |
| `net-asia-4.123987465.xyz` | `KZ` | `🇰🇿 AS-2` |
| `chain-russia-1.123987465.xyz` | `RU` | `🇷🇺 RU-1` |
| the first through the last | | `🇰🇿 AS-1 \| by 🇷🇺 RU-1` |

The region codes are `vpn_deployments_region_codes` and the flags are built
from `vpn_deployments_regional_indicator_symbols`, both of
`group_vars/all/0_defaults/regions.yaml`, so a region renamed there is
renamed in the panel too.

The exits of an exclusive profile are numbered among themselves and named by
`vpn_server_remnawave_hosts_remark_exclusive_format`: `🇨🇿 EU-1 · Xenus-team`,
`🇨🇿 EU-1 · Xenus-team | by 🇷🇺 RU-1`. So the shared numbering has no gaps, and
neither has an exclusive squad's own list.

The numbering is per region and per collection, counted from one in the order
of the domains' own indexes: it closes the gaps DNS leaves, so `net-asia-2`
and `net-asia-4` are `AS-1` and `AS-2`. Adding a domain in the middle of a
region therefore renumbers the ones after it, and the panel follows on the
next run - point `vpn_server_remnawave_hosts_labels` at a fixed remark for
any host that must keep its name.

A domain listed in `vpn_server_remnawave_hosts_labels` uses that name instead.
Point it at the remark an existing host already has to make the role **adopt**
that host instead of creating a second one beside it (a host without the
primary tags also needs `vpn_server_remnawave_hosts_adopt_untagged`):

```yaml
vpn_server_remnawave_hosts_labels:
  net-europe-1: "🇩🇪 EU-1"
  chain-russia-1: "RU-1"
```

### Host order

The hosts are handed to `kenyawest.remnawave.hosts` sorted, and it puts them
in the panel in that order. Each host goes to the first group of
`vpn_server_remnawave_hosts_order.groups` it matches, the ones matching none
come last; within a group they are sorted by remark without emoji
(`🇩🇪 EU-1 | by 🇷🇺 RU-1` as `EU-1 | by RU-1`), numbers by value unless
`natural: false`. The default:

```yaml
vpn_server_remnawave_hosts_order:
  enabled: true                 # false keeps the order the model builds
  natural: true                 # EU-2 before EU-10
  groups:
    - via: direct               # 🇩🇪 EU-1
    - via: relation             # hops: 🇫🇷 EU-2 | by 🇳🇱 EU-3
    - via: [chain, relation]    # both ends global
      scopes_all: [global]
    - via: [chain, relation]    # 🇩🇪 EU-1 | by 🇷🇺 RU-1
      scopes_any: [location]
                                # anything else (exclusive chains) last
```

`via` is `direct`, `relation` (a hop published from `remna_node_hops`) or
`chain` (an automatic exit-by-entry pair). `scopes_all` and `scopes_any` match
the access scope kinds of the host's ends (`global`, `location`, `exclusive`):
all of them, or at least one. A group may also carry a `name`, for reading.

### Chains and route ids

```yaml
vpn_server_remnawave_hosts_chain:
  entry_country_codes: [RU]          # existing entry countries
  entry_global_for_non_global: true  # global entries -> non-global exits only
  skip_same_country: true     # no RU-1 by RU-2
  exclude:                    # pairs to rule out on top of that
    - exit: net-europe-15.123987465.xyz
      entries: '*'            # or a list of entry domains
```

| Variable | Default | Meaning |
| --- | --- | --- |
| `vpn_server_remnawave_hosts_chain.entry_global_for_non_global` | `true` | Add shared global chain domains as entries for non-global exits; `false` restores the country-selected pool |
| `vpn_server_remnawave_hosts_vless_route_id_base` | `400` | First generated chain route id |
| `vpn_server_remnawave_hosts_vless_route_id_direct` | `2` | Direct-host route id; empty means unmarked |

### Cleaning

| Variable | Default | Meaning |
| --- | --- | --- |
| `vpn_server_remnawave_hosts_clean_state` | `absent` | `absent` deletes the primary-tagged hosts, `disabled` switches them off |
| `vpn_server_remnawave_hosts_clean_confirm` | `false` | Skip the confirmation prompt |

### Snippets

| Variable | Default | Meaning |
| --- | --- | --- |
The snippet contents are built in
`inventory/group_vars/vpn_server_remnawave/snippets.yaml`, out of the nodes
whose `domains_node_panel` is the panel:

| Snippet (`_key_*` variable) | Default name | Content |
| --- | --- | --- |
| `outbounds_all` | `outbounds_all_prod_1` | One outbound per exit domain, merged into the panel's |
| `rules_all` | `rules_all_prod_1` | One rule per chained exit, merged into the panel's |
| `balancers_all` | `balancers_all_prod_1` | One balancer per censorship geo with `all` outbounds |
| `outbounds_default` | `outbounds_default_prod_1` | `DIRECT` (freedom) and `BLOCK` (blackhole) |
| `rules_default` | `rules_default_prod_1` | `geoip:private` and `geosite:private` to `BLOCK` |
| `outbounds_warp` | `outbounds_warp_prod_1` | `out-warp-socks`, the microwarp SOCKS5 proxy beside the node; declared by the `warp` composition fragment and embedded in global-geo profiles only |
| `rules_warp` | `rules_warp_prod_1` | Selected domains to `out-warp-socks` for unmarked/direct traffic only; after `rules_default` and before `rules_all`, without intercepting explicit chains |

Exits and their outbound tags:

| Domain type | Example domain | Outbound tag |
| --- | --- | --- |
| `net-location` | `net-europe-3.<xray base>` | `out-chain-eu-tcp-001`, numbered per region and protocol in domain index order |
| `net-protocol` | `net-global-reality-xhttp.<xray base>` | `out-chain-global-xhttp-all` (`out-chain-ru-...` for russia) |

and the balancers select the `all` outbounds of their geo:
`bal-global-all-001: [out-chain-global-tcp-all, out-chain-global-xhttp-all]`.
A domain several nodes publish is one outbound.

| Variable | Default | Meaning |
| --- | --- | --- |
| `vpn_server_remnawave_snippets_key_*` | see above | Panel snippet names |
| `vpn_server_remnawave_snippets_whole` | `[]` | Additional standalone snippets written whole; composition declares defaults, WARP and balancers |
| `vpn_server_remnawave_snippets_outbounds_plan` | built | Every exit's outbound, as `{kind, address, protocol, template, tag, ...}` |
| `vpn_server_remnawave_snippets_template_revision` | `'001'` | Suffix of the template variable names |
| `vpn_server_remnawave_snippets_default_protocol_type` | `vless-reality-tcp` | Used by a node that declares no `remna_node_primary_protocol_type` |
| `vpn_server_remnawave_snippets_outbound_tag_prefix` | `out-chain` | Prefix of the outbound tags |
| `vpn_server_remnawave_snippets_outbound_tag_index_width` | `3` | Zero padding of the per-region index |
| `vpn_server_remnawave_snippets_outbound_tag_all_suffix` | `all` | Last part of the tag of an `all` outbound |
| `vpn_server_remnawave_snippets_balancer_tag_prefix` | `bal` | First part of a balancer tag |
| `vpn_server_remnawave_snippets_balancer_tag_suffix` | `all-001` | Last part of a balancer tag |
| `vpn_server_remnawave_snippets_vless_route_id_range` | `[400, 499]` | Range the generated route ids must fall in |
| `vpn_server_remnawave_snippets_sync` | `on_change` | Whether to push the snippets into the profiles embedding them |

Outbound templates live beside the inventory as
`group_vars/vpn_server_remnawave/snippet_<protocol key>_<revision>.yaml` and
define one variable of the same name, for example `vless_reality_tcp_001`.
The protocol key is the key of `remna_protocol_types` whose `full` value a
node declares in `remna_node_primary_protocol_type`. A template is rendered
once per exit with `node_address` set to that exit's domain, and
`service_user_id` and `vpn_server_remnawave_xray_reality_password` of the
panel host in scope; its `tag` is replaced with the planned one.

Dependencies
------------

`kenyawest.remnawave` >= 1.2.1, declared in `roles/requirements.yaml`, and
`kwtoolset/resolve_host_relations`.

Example Playbook
----------------

```yaml
- name: Generate Remnawave snippets (outbounds and rules)
  hosts: vpn_server_remnawave
  become: false
  gather_facts: false
  vars:
    vpn_server_remnawave_generate_stages: [snippets]
  roles:
    - configure_remnawave_panel_generate_setup
```

`playbooks/anti_censorship/server/remnawave_generate_snippets.yaml`,
`remnawave_generate_config_profiles.yaml`, `remnawave_generate_squads.yaml`,
`remnawave_generate_nodes.yaml` and `remnawave_generate_hosts.yaml` are exactly
this, one stage each. Run them in
that order, so the snippets a profile embeds, the outbounds a host's route id
points at and the nodes it binds to already exist. All
support `--check`, and end with a list of what was (or would be) added,
modified, left out and retired.

`remnawave_generate_all.yaml` runs the five stages in that order in one play,
so the model is built once for all of them, and ends with [verify](#verifying):

```sh
ansible-playbook -i inventory/production.yml playbooks/anti_censorship/server/remnawave_generate_all.yaml --check --diff
ansible-playbook -i inventory/production.yml playbooks/anti_censorship/server/remnawave_generate_all.yaml
ansible-playbook -i inventory/production.yml playbooks/anti_censorship/server/remnawave_verify.yaml
```

A run against a panel other than the inventory's - a throwaway one - is a
matter of extra vars: `vpn_server_remnawave_panel_url`,
`vpn_server_remnawave_api_token`, `vpn_server_remnawave_access_mode: api_token`
and `vpn_server_remnawave_config_profiles_adopt_untagged: true` to take over
its hand-made `Default-Profile`; override the private keys, the REALITY
password, `service_user_id` and `warp_socks5_pass` too, so no production secret
reaches it. Squads it lacks are reported, not created.

Moving a panel onto per-scope profiles
--------------------------------------

On a panel whose nodes activate hand-made profiles (a `Reverse` with
`VLESS_TCP_REALITY_REVERSE`), one `remnawave_generate_all.yaml` run moves them
over in a safe order:

1. **config_profiles** creates `Reverse-RU` (new inbounds, beside the hand-made
   profile, which is left alone) and takes over tagged exclusive profiles by
   their inbound tag;
2. **squads** grants the new inbounds to the squads that held the old ones, so
   no user loses a node;
3. **nodes** switches every node to its profile, **hosts** re-attaches the
   hosts, and the profiles left with no node are retired.

Afterwards, by hand: enable the new hosts, delete the hand-made profiles and
hosts verify lists as unused, and make sure `service_user_id` - which chained
hops log into the exits as - is in a squad holding the exclusive profiles'
inbounds.

License
-------

MIT

Author Information
------------------

Kenya-West
