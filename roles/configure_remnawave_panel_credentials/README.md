configure_remnawave_panel_credentials
=====================================

Fills the credentials of a Remnawave panel host (`vpn_server_remnawave`)
that are still missing from its `host_vars/`, and writes them back there.
A variable counts as missing when it is undefined, empty or an
`<angle bracket>` placeholder. Values that are already set are checked
against the live panel (`crpc_sync_stale`, on by default), so a recreated
panel is brought back in line with host_vars:

| Set value the live panel no longer knows | What happens |
| --- | --- |
| Panel API token (its `uuid` claim is not among `GET /api/tokens`) | replaced: a new token, written back |
| Node `SECRET_KEY` made by another panel (another CA or JWT key) | replaced from `GET /api/keygen` |
| caddy API key missing from `users.json` | added to the portal again as it is |
| `service_user_id` with no panel user | the user is created with that UUID |
| Portal admin username, password, email or TOTP secret | `users.json` is set to host_vars |

REALITY keys and a service user carrying another UUID are never replaced:
the first changes every client, the second stops the run.

The services that use the panel are listed in
`inventory/group_vars/vpn_server_remnawave/api_consumers.yaml`
(`vpn_server_remnawave_api_consumers`): the subscription page, the mini app
and each bot, with the variable or list item key of their panel token, caddy
key and generated secrets. Their catalog entries are built from that list
(`crpc_consumer_catalog`); a new bot only needs an entry there.

`playbooks/anti_censorship/server/remna.yaml` runs it in two phases (tag
`credentials`, also part of `update_config_hard`):

1. **`tasks_from: generate`**, before `install_vpn_server_remnawave` renders
   the stack: the secrets Ansible makes itself. These are the panel
   `APP_SECRET`, the Postgres and metrics passwords, the webhook secret, the
   superadmin's username and password, the caddy-security portal's route, user
   and password, the bot webhook and web API tokens and the cabinet JWT secret.
   When the Postgres password was a placeholder and the database already runs,
   the `postgres` user gets the new password through `psql`, so the volume does
   not have to be wiped.
2. **`main`**, once the stack runs:
   - **Stale values** (`tasks/stale.yml`, before anything is filled): see
     the table above.
   - **Superadmin**: registered on a fresh panel (`POST /api/auth/register`),
     signed in on any other. The calls go to `http://127.0.0.1:3000` on the
     host, past caddy-security, with `X-Forwarded-For` and
     `X-Forwarded-Proto: https`; the backend drops requests without them.
     If the panel refuses the credentials, the run stops. Reset with
     `docker exec -it remnawave remnawave` → *Reset superadmin*.
   - **Panel API tokens**, one per consumer (the admin session token works
     only with `X-Remnawave-Client-Type: browser`): Ansible, the subscription page,
     the mini app, each configured bot (`vpn_server_remnawave_api_consumers`). A token's value is shown only when it
     is created, so a token of the same name whose value the inventory lost is
     deleted and created again.
   - **Node `SECRET_KEY`** (`GET /api/keygen`).
   - **caddy-security portal**: the admin's username, password and email are brought
     in line with host_vars (`AUTHP_ADMIN_*` seeds the admin only while there is
     none). The missing API keys are added to `users.json` the way the portal
     stores them (go-authcrunch 1.0.x): 72 alphanumeric characters, the first
     24 as `prefix`, the bcrypt hash of the whole key as `payload`. The store
     reads the file only when it starts and writes its whole state back on its
     own changes, so the container is stopped while the file is edited. Every
     new key is checked against the public panel address before it is written
     back. A key with the same comment (`ansible:<consumer>`) is replaced.
   - **Portal MFA** (the portal requires it):
     `vpn_server_remnawave_custom_login_route_mfa_secret` is the admin's TOTP
     secret: 64-92 alphanumeric characters whose raw bytes are the HMAC key.
     - Missing, and the admin already enrolled an authenticator in the portal:
       that secret is adopted and written to host_vars.
     - Missing, and no authenticator: a new secret is generated and added to
       `users.json` with the comment `ansible`.
     - Set: the role makes sure the admin has it.

     `vpn_server_remnawave_custom_login_route_mfa_uri` gets the `otpauth://`
     URI for an authenticator app, as the portal builds it (unpadded base32 of
     the secret's bytes).

`crpc_renew_kinds` makes some kinds count as missing even when they are
set, and replaces their values. `configure_remnawave_panel_reset` uses
`[panel_token, node_secret]` after it wipes the database those values lived
in.

   - **What the panel holds** (last, `tasks_from: from_panel`; from the
     controller through the public panel address with the Ansible API token,
     `crpc_api_panel`). Never renewed (`crpc_renew_kinds`).
     - `vpn_server_remnawave_inbounds_private_keys`: every REALITY tag of
       `vpn_server_remnawave_config_profiles_base` keeps the key the panel's
       config profiles hold for it (or for most of its derived
       `<tag>_<suffix>` inbounds). The tags the panel has none for, and
       `common`, get the shared key: the one most tags hold, else a new one
       from `GET /api/system/tools/x25519/generate`. Written as a whole to
       `vpn_server_remnawave/inbounds_private_keys.yaml`.
     - `vpn_server_remnawave_xray_reality_password`: the public key of the
       shared key, which the chain outbounds dial every inbound with
       (computed on the controller). Tags on another key are reported: the
       chains cannot reach them.
     - `service_user_id`: the VLESS UUID of the panel user
       `vpn_server_remnawave_service_user_name` (`chain` when empty, then
       written back too). Created when the panel has no such user: unlimited,
       expiring 2099, tagged `SERVICE_ACCOUNTS`, in every internal squad the
       panel has at that point. When `service_user_id` is set and the panel
       has no such user, it is created with that UUID (`POST /api/users` with
       `vlessUuid`), so the nodes' chain outbounds keep working; a user with
       another UUID stops the run.

     The `remnawave_generate_*` playbooks run it too, before they build their
     model. In check mode it writes and creates nothing and goes on with what
     it would write (new keys and a stand-in user UUID differ from the ones a
     real run makes).

Bot entries (`vpn_server_remnawave_tgbot_*_settings` items) are handled
only once the item's `bot_token` is real (`requires` in the consumer list).

Tests: `python3 -m unittest discover -s roles/configure_remnawave_panel_credentials/tests`.

Afterwards, redeploy whatever uses the new values: the subscription page,
mini app and bot playbooks, and the nodes (for `SECRET_KEY`).

Write-back
----------

Each value goes into the host_vars file that defines its variable. The
scalar is replaced in the text, so comments and layout stay as they are,
and a `~` backup is kept. A variable that no file defines is added to
`crpc_default_file` (`vpn_server_remnawave/remna_credentials.yaml`). A
variable defined in two files stops the run. The new values are also set as
facts for the rest of the run.

Check mode reports what would be filled. It writes nothing and does not
register, create tokens or touch the portal.

Variables
---------

| Variable | Default | Description |
| --- | --- | --- |
| `crpc_catalog` | see `defaults/main.yml` | The credentials: variable, kind (`default`, `generated`, `panel_token`, `caddy_key`, `caddy_mfa`, `node_secret`, `reality_keys`, `reality_password`, `service_user`) and how to make it. |
| `crpc_consumers` | `vpn_server_remnawave_api_consumers` | The services that use the panel; see `crpc_consumer_catalog` in `filter_plugins/crpc.py`. |
| `crpc_sync_stale` | `true` | Replace or re-add set values the live panel no longer knows. |
| `crpc_skip_vars` | `[]` | Catalog variables to leave alone on this host. |
| `crpc_renew_kinds` | `[]` | Kinds to issue again even when set. |
| `crpc_mfa_label` / `crpc_mfa_issuer` | `AUTHP:<email>` / `AUTHP` | Label and issuer of the otpauth URI. |
| `crpc_host_vars_dir` | `{{ inventory_dir }}/host_vars/{{ inventory_hostname }}` | Where the values are written. |
| `crpc_default_file` | `vpn_server_remnawave/remna_credentials.yaml` | For variables no file defines. |
| `crpc_panel_api_url` | `http://127.0.0.1:3000` | The backend as the host reaches it. |
| `crpc_token_expires_days` | `36500` | Lifetime of new panel API tokens. |
| `crpc_panel_domain` | `domains_keys.remnawave` | Public address the caddy keys are checked against. |
| `crpc_caddy_users_file` | `<panel project>/users/users.json` | The portal's identity store. |
| `crpc_api_panel` | public panel URL, Ansible API token, caddy key | How the REALITY keys are read from the controller. |
| `crpc_reality_keys_file` | `vpn_server_remnawave/inbounds_private_keys.yaml` | Where the REALITY keys are written when no file defines them. |
| `crpc_panel_setup_file` | `vpn_server_remnawave/remna_setup.yaml` | Where the REALITY password and the service user are written when no file defines them. |
| `crpc_service_user_name` / `_tag` / `_expire_at` / `_description` | `chain`, `SERVICE_ACCOUNTS`, 2099 | The service user, when it is created. |
| `crpc_special_chars` | `-=+!#()[]` | Special characters of generated passwords (no `$`: compose env files interpolate it). |
