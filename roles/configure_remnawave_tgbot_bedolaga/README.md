# configure_remnawave_tgbot_bedolaga

Declares what is **inside** the Bedolaga bots of a panel server: tariffs, promo codes, servers, payment methods,
menus, texts, settings and access. The bots themselves are deployed by
[install_vpn_server_remnawave_tgbot_bedolaga](../install_vpn_server_remnawave_tgbot_bedolaga).

This role is an adapter between the inventory and the
[`kenyawest.bedolaga`](https://github.com/Kenya-West/bedolaga-ansible-collection) collection (installed from
`roles/requirements.yaml`). For each entry of `vpn_server_remnawave_tgbot_bedolaga_settings` it uses:

| Collection variable | Taken from |
|---|---|
| `bedolaga_url` | `vpn_server_remnawave_tgbot_bedolaga_instance_base_url`, with `https://` |
| `bedolaga_api_key` | `web_api_default_token` of the bot |
| `bedolaga_bot_token`, `bedolaga_admin_telegram_id` | `bot_token` and the first of `admin_ids` |
| `bedolaga_<key>` | `<key>` of the declared state |

`bedolaga_no_log`, `bedolaga_update_secret`, `bedolaga_timeout` and the other options of the collection's role keep
their names and defaults.

## Declaring the state

Nothing is declared by default, and a bot without a state is skipped, unless it [sells the tiers](#selling-the-tiers). Put what all bots of a server share in
`vpn_server_remnawave_tgbot_bedolaga_state`, and what belongs to one bot in its `state`:

```yaml
vpn_server_remnawave_tgbot_bedolaga_state:
  settings:
    REFERRAL_COMMISSION_PERCENT: 25
  promo_groups:
    - name: Friends
      server_discount_percent: 10

vpn_server_remnawave_tgbot_bedolaga_settings:
  - name: main
    # ...
    state:
      tariffs:
        - name: Standard
          period_prices: {30: 19900, 90: 49900} # days: kopeks
          promo_groups: [Friends]
        - name: Old
          state: absent
```

- Dictionaries such as `settings` are merged. A list of the bot **replaces** the shared list with the same key.
- Entities that are not listed stay as they are. Remove one with `state: absent`.
- The keys are the [state variables](https://github.com/Kenya-West/bedolaga-ansible-collection/blob/master/roles/bedolaga/README.md#state)
  of the collection's role without `bedolaga_`. For the options of an entry, run
  `ansible-doc kenyawest.bedolaga.tariff` (or another module).
- A setting that the bot reads from its `.env` is locked there and cannot be managed here. That covers `SALES_MODE`,
  `TRIAL_*`, `CABINET_*` and everything in `extra_env`.

## Selling the tiers

The tariffs come from the tiers, so prices and limits are written once, in `inventory/group_vars/all/0_defaults/tiers.yaml`,
where all keys are described. A tier with `plans` is sold; one without is not. While no tier has a plan, nothing of this
section happens.

| In the bot | Taken from |
|---|---|
| Tariff | each plan of `vpn_tiers`, once for the global line, once per reverse line, or with `lines: all` one tariff for all of them (`Pro`, `Pro Reverse RU`, `Pro All`) |
| Its squad | the panel's internal squad tagged `TIER:<NAME>` or `TIER:<NAME>:REVERSE_<CODE>`; with `lines: all` every one of them |
| `tier_level`, order | the place of the tier's `level` among all levels, from 1 |
| Trial | `vpn_trial`, as a disabled tariff: hidden from buyers, given to new users |
| Server names | titles of the tiers |

- Generate the squads first (`remnawave_generate_squads.yaml`). A plan whose squad is missing or has no inbounds stops the
  run before anything changes, because a tariff without squads would give every server.
- Entries of `state.tariffs` with the same name are laid over the generated tariff, key by key. Use that for what only this
  bot has, such as `promo_groups`. Other entries are added.
- To change a title, set `renamed_from` to the old one. Otherwise the bot gets a second tariff.
- Tariffs are never deleted. One that sells tier squads without a plan is reported, and with
  `vpn_server_remnawave_tgbot_bedolaga_stale_tariffs: disable` no longer sold.
- `Стандартный`, which a new bot creates for itself with all servers, is disabled while it has no squads.
- `sell_tiers: false` in the settings of a bot turns this off. A bot with `sales_mode: classic` or without a cabinet does not
  sell the tiers either.
- New prices and limits leave current subscriptions as they are. New squads reach current subscribers at once.
- A purchase replaces the squads of the user in the panel, including squads given by hand.

## Running

```sh
ansible-playbook -i inventory/production.yml \
  playbooks/anti_censorship/server/remna_tgbot_bedolaga_configure.yaml --limit=<server> --check --diff
```

The playbook runs on the controller and reaches the bots over HTTPS, without SSH. Remove `--check` to apply. To read
what a bot contains, add `-e '{"bedolaga_gather": ["tariff", "server"]}'`; the result is in the fact
`bedolaga_entities`.

## Things to know

- A bot is skipped, with a message, while `bot_token` is the placeholder from the template or `web_api_enabled` is off.
- The cabinet API, which holds tariffs, payment methods, roles and most of the content, works only when the bot has a
  cabinet (an entry with the same index in `vpn_server_remnawave_tgbot_bedolaga_cabinet_settings`).
- Changes are made as the first of `admin_ids` and appear under that administrator in the bot's audit log. If that
  person has never opened the bot, signing in creates their user, even with `--check`.
- The collection supports bot v5.4.0, while the bot is deployed as `:latest`.

## Tests

```sh
python3 -m unittest discover -s roles/configure_remnawave_tgbot_bedolaga/tests -v
```

They check what the tiers become, and run the playbook against a mock bot and panel with the installed collections.
