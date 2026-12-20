# -*- coding: utf-8 -*-
"""Filters of configure_remnawave_panel_credentials.

- crpc_pending: which entries of the secret catalog still need a value;
- crpc_set_items / crpc_consumer_catalog: the values that are set, and the
  catalog entries of the services listed in vpn_server_remnawave_api_consumers;
- crpc_stale_panel_tokens / crpc_node_secret_stale / crpc_caddy_absent_keys:
  set values the live panel or portal no longer knows;
- crpc_fill_files: write values into the host_vars files that define them,
  in place, so comments and layout stay as they are;
- crpc_runtime_vars: the same values as variables for the rest of the run;
- crpc_caddy_admin / crpc_caddy_update: read and edit the users.json of the
  caddy-security local identity store (go-authcrunch 1.0.x);
- crpc_reality_keys: the REALITY private keys of the inbounds, adopted from
  the panel's config profiles or taken from keypairs the panel generated;
- crpc_reality_password: the REALITY password (public key) the chain
  outbounds dial those inbounds with;
- crpc_bcrypt_verify: check a password against a bcrypt hash.

Values are written into the YAML text rather than into a parsed structure that
is dumped again, as roles/setup/secrets/filter_plugins/secrets_preserve.py
does: PyYAML's compose() gives every scalar its position in the source, so the
value can be cut in and everything around it stays byte for byte the same.
"""

from __future__ import absolute_import, division, print_function

__metaclass__ = type

import base64
import datetime
import hashlib
import hmac
import json
import os
import re
import struct

import yaml

from ansible.errors import AnsibleFilterError

try:
    import bcrypt

    HAS_BCRYPT = True
except ImportError:  # pragma: no cover
    HAS_BCRYPT = False

# A value between angle brackets is how this inventory marks "fill this in".
PLACEHOLDER_RE = re.compile(r'^<.*>$', re.DOTALL)
NULL_TAG = 'tag:yaml.org,2002:null'
ZERO_TIME = '0001-01-01T00:00:00Z'
KINDS = ('default', 'generated', 'panel_token', 'caddy_key', 'caddy_mfa', 'node_secret',
         'reality_keys', 'reality_password', 'service_user')
# Kinds crpc_renew_kinds cannot renew: a new REALITY key changes the public key
# of every client of the inbound, and the service user's UUID is in every chain
# outbound of every node.
NOT_RENEWABLE = ('reality_keys', 'reality_password', 'service_user')
# An X25519 private key as Xray and the panel write it: 32 bytes, base64url.
X25519_KEY_RE = re.compile(r'^[A-Za-z0-9_-]{43}=?$')


def _missing(value):
    """Whether a variable value still needs filling."""
    if value is None:
        return True
    if isinstance(value, str):
        stripped = value.strip()
        return not stripped or bool(PLACEHOLDER_RE.match(stripped))
    if isinstance(value, (dict, list)):
        return not value
    return False


def _plain(value):
    """A native copy of templated containers: rebuild, never deepcopy."""
    if isinstance(value, dict):
        return dict((str(k), _plain(v)) for k, v in value.items())
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, str):
        return str(value)
    return value


# --------------------------------------------------------------------------
# Catalog
# --------------------------------------------------------------------------

def _catalog_items(catalog, values, kinds=None, caller='crpc_pending'):
    """Every value the catalog describes, set or not, as (item, current).

    See crpc_pending for the item keys; `renew` is left to the caller.
    """
    if not isinstance(catalog, list):
        raise AnsibleFilterError('%s: catalog must be a list' % caller)
    if values is None:
        values = {}
    wanted = set(kinds) if kinds else set(KINDS)
    for number, entry in enumerate(catalog):
        kind = entry.get('kind')
        if kind not in KINDS:
            raise AnsibleFilterError('%s: entry %s has unknown kind %r' % (caller, entry.get('var'), kind))
        if kind not in wanted:
            continue
        var = entry['var']
        current = values[var] if var in values else None
        base = {
            'kind': kind,
            'var': var,
            'value': entry.get('value'),
            'file': entry.get('file'),
        }
        generate = _plain(entry.get('generate') or {})
        if not entry.get('key'):
            yield (dict(base, path=[var], label=var, id='%d' % number,
                        name=entry.get('name'), comment=entry.get('comment'),
                        generate=dict(generate, name='%d' % number)), current)
            continue
        # One value per item of a list variable.
        if current is None or current == '':
            continue
        if not isinstance(current, list):
            raise AnsibleFilterError('%s: %s must be a list for key %s' % (caller, var, entry['key']))
        for index, list_item in enumerate(current):
            if not isinstance(list_item, dict):
                continue
            requires = entry.get('requires')
            if requires and _missing(list_item.get(requires)):
                continue
            label = str(list_item.get('name') or index)
            fmt = {'label': label, 'index': index}
            yield (dict(
                base,
                path=[var, index, entry['key']],
                label='%s[%s].%s' % (var, label, entry['key']),
                id='%d_%d' % (number, index),
                generate=dict(generate, name='%d_%d' % (number, index)),
                name=(entry.get('name') or '').format(**fmt)[:30] or None,
                comment=(entry.get('comment') or '').format(**fmt) or None,
            ), list_item.get(entry['key']))


def crpc_pending(catalog, values, kinds=None, renew_kinds=None, stale=None):
    """The catalog entries whose variable is empty, null or a placeholder.

    catalog: list of entries, see defaults/main.yml.
    values:  the host's variables: hostvars[inventory_hostname]. Only the
             values looked at are templated, so list items whose other keys
             resolve only in another context (current_index) do no harm.
    kinds:   only these kinds (all by default).
    renew_kinds: kinds whose values are replaced even when they are set
             (after the panel database was wiped, its tokens are void).
    stale:   labels of set values the live panel no longer accepts (see
             crpc_stale_panel_tokens): replaced like renewed ones.

    Returns flat items: {id, path, kind, label, var, generate, value, name,
    comment, renew}. `generate` is the entry's generator options with `name`
    set to the item id, ready for setup/common's generate_passwords.yml.
    `path` is [var] or [var, index, key]; `name` and `comment` have {label}
    replaced by the list item's `name` (its index when it has none). `renew`
    is true when a set value is replaced.
    """
    renew = set(renew_kinds or []) - set(NOT_RENEWABLE)
    stale = set(stale or [])
    pending = []
    for item, current in _catalog_items(catalog, values, kinds):
        replace = item['kind'] in renew or (item['label'] in stale and item['kind'] not in NOT_RENEWABLE)
        if replace or _missing(current):
            pending.append(dict(item, renew=replace and not _missing(current) or item['kind'] in renew))
    return pending


def crpc_set_items(catalog, values, kinds=None):
    """The catalog values that are set, with their value as `current`.

    The values are secrets: use it with no_log.
    """
    return [dict(item, current=_plain(current))
            for item, current in _catalog_items(catalog, values, kinds, 'crpc_set_items')
            if not _missing(current)]


def crpc_consumer_catalog(consumers):
    """Catalog entries of the services that use the panel, out of a list.

    consumers: vpn_server_remnawave_api_consumers, one entry per service:
      name        the panel token name and the caddy key comment
                  (`ansible:<name>`); for a list, `<name>-<item name>`
      settings    optional: a list variable, one item per instance (bots);
                  then panel_token, caddy_key and generated name keys of each
                  item, otherwise variables
      requires    with settings: only items whose `requires` key is set
      panel_token the Remnawave API token of the service
      caddy_key   the caddy-security API key (X-Api-Key) of the service
      generated   {var or key: generator options}: secrets Ansible makes for
                  the service (see roles/setup/common generate_passwords.yml)
      file        without settings: where its variables are added when no
                  host_vars file defines them

    Returns entries in the format of crpc_catalog.
    """
    if consumers is None:
        return []
    if not isinstance(consumers, list):
        raise AnsibleFilterError('crpc_consumer_catalog: the consumers must be a list')
    entries = []
    seen = set()
    for consumer in _plain(consumers):
        if not isinstance(consumer, dict) or not consumer.get('name'):
            raise AnsibleFilterError('crpc_consumer_catalog: every consumer needs a name: %r' % (consumer,))
        name = str(consumer['name'])
        if name in seen:
            raise AnsibleFilterError('crpc_consumer_catalog: consumer %s is listed twice' % name)
        seen.add(name)
        settings = consumer.get('settings')
        unknown = set(consumer) - set(['name', 'settings', 'requires', 'panel_token', 'caddy_key',
                                       'generated', 'file', 'description'])
        if unknown:
            raise AnsibleFilterError('crpc_consumer_catalog: consumer %s has unknown keys: %s'
                                     % (name, ', '.join(sorted(unknown))))
        if consumer.get('requires') and not settings:
            raise AnsibleFilterError('crpc_consumer_catalog: consumer %s: requires needs settings' % name)
        label = name + '-{label}' if settings else name

        def entry(target, kind, **extra):
            out = dict(extra, kind=kind)
            if settings:
                out.update(var=str(settings), key=str(target))
                if consumer.get('requires'):
                    out['requires'] = str(consumer['requires'])
            else:
                out['var'] = str(target)
                if consumer.get('file'):
                    out['file'] = str(consumer['file'])
            return out

        for target, options in (consumer.get('generated') or {}).items():
            entries.append(entry(target, 'generated', generate=options or {}))
        if consumer.get('panel_token'):
            entries.append(entry(consumer['panel_token'], 'panel_token', name=label))
        if consumer.get('caddy_key'):
            entries.append(entry(consumer['caddy_key'], 'caddy_key', comment='ansible:' + label))
    return entries


def crpc_token_uuid(token):
    """The `uuid` claim of a Remnawave API token (a JWT); '' when unreadable."""
    try:
        payload = str(token).split('.')[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + '=' * (-len(payload) % 4)))
        return str(claims.get('uuid') or '')
    except (IndexError, ValueError, TypeError, AttributeError):
        return ''


def crpc_stale_panel_tokens(items, panel_tokens):
    """Labels of the panel_token items whose token the panel no longer has.

    items:        crpc_set_items(..., ['panel_token']).
    panel_tokens: the tokens the panel lists (GET /api/tokens: response.tokens).
    A token is known by the `uuid` claim it carries.
    """
    known = set(str(t.get('uuid')) for t in _plain(panel_tokens) or [] if isinstance(t, dict))
    return [i['label'] for i in items or []
            if i.get('kind') == 'panel_token' and crpc_token_uuid(i.get('current')) not in known]


def _secret_key_doc(value):
    try:
        doc = json.loads(base64.b64decode(str(value)))
    except (ValueError, TypeError):
        return None
    return doc if isinstance(doc, dict) else None


def crpc_node_secret_stale(current, panel):
    """Whether a node SECRET_KEY no longer belongs to the panel.

    current: vpn_server_remnawave_node_secret_key.
    panel:   the one the panel gives now (GET /api/keygen: response.secretKey).
    Each call gives a new node certificate, so only what identifies the panel
    is compared: its CA certificate and the public key of its JWTs.
    """
    have, want = _secret_key_doc(current), _secret_key_doc(panel)
    if want is None:
        raise AnsibleFilterError('crpc_node_secret_stale: the panel gave no readable SECRET_KEY')
    if have is None:
        return True
    return any(have.get(k) != want.get(k) for k in ('caCertPem', 'jwtPublicKey'))


def crpc_runtime_vars(items):
    """{var: value} for the top-level items of [{path, value}].

    Items of list variables are only written to their files: the playbooks of
    the services they belong to read them on their own runs.
    """
    return dict((item['path'][0], item['value']) for item in items if len(item['path']) == 1)


# --------------------------------------------------------------------------
# YAML write-back
# --------------------------------------------------------------------------

def _yaml_scalar(value):
    """The value as a YAML double-quoted scalar; !unsafe when Jinja-like."""
    text = json.dumps(str(value), ensure_ascii=False)
    if '{{' in value or '{%' in value or '{#' in value:
        return '!unsafe ' + text
    return text


def _top_keys(text):
    """Top-level keys of a YAML text, with their key and value nodes."""
    try:
        root = yaml.compose(text)
    except yaml.YAMLError as error:
        raise AnsibleFilterError('crpc_fill_files: not valid YAML: %s' % error)
    if not isinstance(root, yaml.MappingNode):
        return {}
    return dict((k.value, (k, v)) for k, v in root.value if isinstance(k, yaml.ScalarNode))


def _mapping_get(node, key):
    for key_node, value_node in node.value:
        if isinstance(key_node, yaml.ScalarNode) and key_node.value == key:
            return key_node, value_node
    return None, None


def _value_edit(text, key_node, value_node, quoted, label, force=False):
    """(start, end, replacement) that puts quoted in place of value_node."""
    if not isinstance(value_node, yaml.ScalarNode):
        raise AnsibleFilterError('crpc_fill_files: %s is not a scalar in the file' % label)
    raw = text[value_node.start_mark.index:value_node.end_mark.index]
    if not force and value_node.tag != NULL_TAG and not _missing(value_node.value):
        raise AnsibleFilterError(
            'crpc_fill_files: %s already has a value in the file; refusing to replace it' % label)
    if value_node.tag == NULL_TAG and not raw.strip():
        # `key:` or `key: # comment`: an empty node has no span of its own.
        colon = text.index(':', key_node.end_mark.index)
        return (colon + 1, colon + 1, ' ' + quoted)
    return (value_node.start_mark.index, value_node.end_mark.index, quoted)


def _yaml_block(var, value):
    """`var:` and value as a YAML block, without the final newline."""
    return yaml.safe_dump({str(var): _plain(value)}, default_flow_style=False,
                          sort_keys=False, allow_unicode=True, width=1000).rstrip('\n')


def _block_edit(text, key_node, value_node, block, label, force=False):
    """(start, end, replacement) that puts a whole `var: <block>` in place of
    an empty or placeholder top-level value."""
    if key_node.start_mark.column != 0:
        raise AnsibleFilterError('crpc_fill_files: %s is not at the start of a line' % label)
    if not force and not (isinstance(value_node, yaml.ScalarNode)
                          and (value_node.tag == NULL_TAG or _missing(value_node.value))):
        raise AnsibleFilterError(
            'crpc_fill_files: %s already has a value in the file; refusing to replace it' % label)
    raw = text[value_node.start_mark.index:value_node.end_mark.index]
    if isinstance(value_node, yaml.ScalarNode) and not raw.strip():
        end = text.index(':', key_node.end_mark.index) + 1
    else:
        end = value_node.end_mark.index
    return (key_node.start_mark.index, end, block)


def _item_edit(text, var_value, index, key, quoted, label, force=False):
    """The edit for key of the index-th item of a block sequence."""
    if not isinstance(var_value, yaml.SequenceNode) or index >= len(var_value.value):
        raise AnsibleFilterError('crpc_fill_files: %s: no list item %s in the file' % (label, index))
    item = var_value.value[index]
    if not isinstance(item, yaml.MappingNode) or not item.value:
        raise AnsibleFilterError('crpc_fill_files: %s: list item %s is not a mapping' % (label, index))
    key_node, value_node = _mapping_get(item, key)
    if key_node is not None:
        return _value_edit(text, key_node, value_node, quoted, label, force)
    if item.flow_style:
        raise AnsibleFilterError('crpc_fill_files: %s: flow-style item, add the key by hand' % label)
    # Insert the key after the line of the item's first key.
    first_key = item.value[0][0]
    column = first_key.start_mark.column
    line_end = text.find('\n', first_key.end_mark.index)
    if line_end == -1:
        text_end = len(text)
        return (text_end, text_end, '\n' + ' ' * column + '%s: %s' % (key, quoted))
    return (line_end, line_end, '\n' + ' ' * column + '%s: %s' % (key, quoted))


def crpc_fill_files(files, items, default_file, base_dir=None):
    """Fill values into the files that define their variables.

    files:        {path: text} of every host_vars file of the host.
    items:        [{path: [var] | [var, index, key], value, force, file,
                  comment}]; force allows replacing a value that is set. A
                  top-level value may be a mapping or a list: it is written as
                  a block, in place of an empty or placeholder value, or
                  appended. `file` is where a top-level variable no file
                  defines is appended (default_file when unset), `comment`
                  the comment lines written above it there.
    default_file: where a top-level variable no file defines is appended.
    base_dir:     what an item's `file` is relative to (the host_vars
                  directory; the directory of default_file when unset).

    Returns {path: new text} for the files that change. Fails when a variable
    is defined in more than one file, or when the target already holds a real
    value: the caller only fills what is missing.
    """
    texts = dict((p, t if isinstance(t, str) else str(t)) for p, t in (files or {}).items())
    base_dir = base_dir or os.path.dirname(default_file)
    parsed = {}

    def keys_of(path):
        if path not in parsed:
            parsed[path] = _top_keys(texts[path]) if texts[path].strip() else {}
        return parsed[path]

    edits = {}
    appends = {}
    for item in items:
        path = item['path']
        var = path[0]
        block = isinstance(item['value'], (dict, list))
        if block and len(path) > 1:
            raise AnsibleFilterError('crpc_fill_files: %s: only top-level values can be blocks' % var)
        quoted = _yaml_block(var, item['value']) if block else _yaml_scalar(str(item['value']))
        force = bool(item.get('force'))
        label = '.'.join(str(p) for p in path)
        owners = [p for p in sorted(texts) if var in keys_of(p)]
        if len(owners) > 1:
            raise AnsibleFilterError(
                'crpc_fill_files: %s is defined in more than one file: %s' % (var, ', '.join(owners)))
        if not owners:
            if len(path) > 1:
                raise AnsibleFilterError('crpc_fill_files: no host_vars file defines %s' % var)
            target = os.path.join(base_dir, item['file']) if item.get('file') else default_file
            comment = ''.join('# %s\n' % line if line else '#\n'
                              for line in str(item.get('comment') or '').rstrip('\n').split('\n')
                              ) if item.get('comment') else ''
            entry = quoted + '\n' if block else '%s: %s\n' % (var, quoted)
            appends.setdefault(target, []).append(comment + entry)
            continue
        owner = owners[0]
        key_node, value_node = keys_of(owner)[var]
        if block:
            edit = _block_edit(texts[owner], key_node, value_node, quoted, label, force)
        elif len(path) == 1:
            edit = _value_edit(texts[owner], key_node, value_node, quoted, label, force)
        else:
            edit = _item_edit(texts[owner], value_node, path[1], path[2], quoted, label, force)
        edits.setdefault(owner, []).append(edit)

    result = {}
    for owner, owner_edits in edits.items():
        text = texts[owner]
        last = len(text) + 1
        for start, end, replacement in sorted(owner_edits, key=lambda e: (e[0], e[1]), reverse=True):
            if end > last:
                raise AnsibleFilterError('crpc_fill_files: overlapping edits in %s' % owner)
            text = text[:start] + replacement + text[end:]
            last = start
        result[owner] = text
    for target, lines in appends.items():
        text = result.get(target, texts.get(target, ''))
        if not text.strip():
            text = '---\n'
        elif not text.endswith('\n'):
            text += '\n'
        result[target] = text + ''.join(lines)
    # Every result must still be valid YAML.
    for target, text in result.items():
        try:
            yaml.safe_load(text.replace('!unsafe ', ''))
        except yaml.YAMLError as error:
            raise AnsibleFilterError('crpc_fill_files: %s would not be valid YAML: %s' % (target, error))
    return result


# --------------------------------------------------------------------------
# caddy-security users.json
# --------------------------------------------------------------------------

def _is_admin(user):
    for role in user.get('roles') or []:
        if isinstance(role, dict) and role.get('name') == 'admin' and role.get('organization') == 'authp':
            return True
        if isinstance(role, str) and role == 'authp/admin':
            return True
    return False


def _totp_secrets(user):
    return [t.get('secret') for t in user.get('mfa_tokens') or []
            if t.get('type') == 'totp' and not t.get('disabled') and not t.get('expired')]


def _now():
    return datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%fZ')


def _bcrypt_hash(secret, cost=10):
    if not HAS_BCRYPT:
        raise AnsibleFilterError('crpc: the python bcrypt library is required on the controller')
    return bcrypt.hashpw(secret.encode('utf-8'), bcrypt.gensalt(cost, prefix=b'2a')).decode('ascii')


def crpc_bcrypt_verify(hashed, secret):
    """Whether secret matches the bcrypt hash."""
    if not HAS_BCRYPT:
        raise AnsibleFilterError('crpc: the python bcrypt library is required on the controller')
    if not hashed or secret is None:
        return False
    try:
        return bcrypt.checkpw(str(secret).encode('utf-8'), str(hashed).encode('ascii'))
    except ValueError:
        return False


def _load_doc(doc):
    if isinstance(doc, str):
        try:
            return json.loads(doc)
        except ValueError as error:
            raise AnsibleFilterError('crpc: users.json is not valid JSON: %s' % error)
    return _plain(doc)


def crpc_caddy_admin(doc, password=None):
    """What users.json holds about its admin: {exists, username, password_ok, comments}."""
    data = _load_doc(doc)
    admins = [u for u in data.get('users') or [] if _is_admin(u)]
    if not admins:
        return {'exists': False, 'username': None, 'password_ok': False, 'comments': [],
                'totp_secrets': []}
    admin = admins[0]
    hashes = [p.get('hash') for p in admin.get('passwords') or []
              if not p.get('disabled') and not p.get('expired')]
    ok = password is not None and any(crpc_bcrypt_verify(h, password) for h in hashes)
    return {
        'exists': True,
        'username': admin.get('username'),
        'password_ok': ok,
        'email': (admin.get('email_address') or {}).get('address'),
        'comments': [k.get('comment') for k in admin.get('api_keys') or []],
        'totp_secrets': _totp_secrets(admin),
    }


def crpc_caddy_absent_keys(doc, items):
    """The caddy_key items whose key the portal admin does not hold.

    doc:   users.json.
    items: crpc_set_items(..., ['caddy_key']), with the key as `current`.
    Such keys are added again as they are, so their consumers keep working.
    """
    data = _load_doc(doc)
    admins = [u for u in data.get('users') or [] if _is_admin(u)]
    held = [k for k in (admins[0].get('api_keys') or [] if admins else [])
            if not k.get('disabled') and not k.get('expired')]
    absent = []
    for item in items or []:
        if item.get('kind') != 'caddy_key':
            continue
        secret = str(item.get('current') or '')
        candidates = [k for k in held if k.get('prefix') == secret[:24]] or held
        if not any(crpc_bcrypt_verify(k.get('payload'), secret) for k in candidates):
            absent.append(item)
    return absent


def _email_record(address):
    address = str(address)
    return {'address': address, 'domain': address.rpartition('@')[2]}


def crpc_caddy_update(doc, username=None, password=None, keys=None, mfa_secret=None, email=None):
    """users.json with the admin's username, password and API keys updated.

    username: set the admin's username when it differs.
    password: set the admin's password when it does not match.
    keys:     [{key, comment}]: each key is added to the admin; any key with
              the same comment is removed first, so a rerun replaces a key it
              could not record.
    mfa_secret: make sure the admin has a TOTP authenticator with this
              secret; when it has none, one is added with the comment
              `ansible` (replacing an older `ansible` one). Others stay.
    email:    set the admin's email address when it differs (AUTHP_ADMIN_EMAIL
              seeds it only while there is no admin).

    Returns {changed, doc: JSON text, reasons}.
    """
    data = _load_doc(doc)
    users = data.get('users') or []
    index = next((i for i, u in enumerate(users) if _is_admin(u)), None)
    if index is None:
        raise AnsibleFilterError('crpc_caddy_update: users.json has no authp/admin user yet')
    admin = users[index]
    reasons = []
    now = _now()

    if username and admin.get('username') != username:
        admin['username'] = username
        reasons.append('admin username')

    if email and not PLACEHOLDER_RE.match(str(email)) and (admin.get('email_address') or {}).get('address') != str(email):
        if '@' not in str(email):
            raise AnsibleFilterError('crpc_caddy_update: %r is not an email address' % str(email))
        record = _email_record(email)
        admin['email_address'] = dict(record)
        admin['email_addresses'] = [dict(record)]
        reasons.append('admin email')

    if password is not None and not crpc_caddy_admin(data, password)['password_ok']:
        records = admin.get('passwords') or []
        record = dict(records[0]) if records else {'purpose': 'generic', 'algorithm': 'bcrypt'}
        record.update({
            'hash': _bcrypt_hash(password, 10),
            'cost': 10,
            'expired': False,
            'expired_at': ZERO_TIME,
            'created_at': now,
            'disabled': False,
            'disabled_at': ZERO_TIME,
        })
        record.setdefault('purpose', 'generic')
        record.setdefault('algorithm', 'bcrypt')
        admin['passwords'] = [record]
        reasons.append('admin password')

    keys = keys or []
    if keys:
        comments = set(k['comment'] for k in keys)
        kept = [k for k in admin.get('api_keys') or [] if k.get('comment') not in comments]
        # The keys that stay: the admin's replaced ones may carry a re-added key.
        prefixes = set(k.get('prefix') for k in kept)
        prefixes.update(k.get('prefix') for i, u in enumerate(users) if i != index
                        for k in u.get('api_keys') or [])
        for key in keys:
            secret = str(key['key'])
            if not re.match(r'^[A-Za-z0-9]{72,}$', secret):
                raise AnsibleFilterError('crpc_caddy_update: API keys must be 72+ alphanumeric characters')
            if secret[:24] in prefixes:
                raise AnsibleFilterError('crpc_caddy_update: API key prefix collision, rerun')
            prefixes.add(secret[:24])
            kept.append({
                'id': key.get('id') or os.urandom(20).hex(),
                'prefix': secret[:24],
                'usage': 'api',
                'comment': key['comment'],
                'payload': _bcrypt_hash(secret, 10),
                'expired': False,
                'expired_at': ZERO_TIME,
                'created_at': now,
                'disabled': False,
                'disabled_at': ZERO_TIME,
            })
        admin['api_keys'] = kept
        reasons.append('API keys: %s' % ', '.join(sorted(comments)))

    if mfa_secret:
        secret = str(mfa_secret)
        if not re.match(r'^[A-Za-z0-9]{64,92}$', secret):
            raise AnsibleFilterError('crpc_caddy_update: the TOTP secret must be 64-92 alphanumeric characters')
        if secret not in _totp_secrets(admin):
            tokens = [t for t in admin.get('mfa_tokens') or [] if t.get('comment') != 'ansible']
            tokens.append({
                'id': _random_alnum(40),
                'type': 'totp',
                'algorithm': 'sha1',
                'comment': 'ansible',
                'secret': secret,
                'period': 30,
                'digits': 6,
                'expired_at': ZERO_TIME,
                'created_at': now,
                'disabled_at': ZERO_TIME,
            })
            admin['mfa_tokens'] = tokens
            reasons.append('TOTP authenticator')

    if reasons:
        admin['last_modified'] = now
        if isinstance(admin.get('revision'), int):
            admin['revision'] += 1
        if isinstance(data.get('revision'), int):
            data['revision'] += 1
        data['last_modified'] = now
    users[index] = admin
    data['users'] = users
    return {'changed': bool(reasons), 'doc': json.dumps(data, indent=2), 'reasons': reasons}


def _random_alnum(length):
    alphabet = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'
    return ''.join(alphabet[b % len(alphabet)] for b in os.urandom(length))


def crpc_totp_uri(secret, label, issuer='AUTHP', digits=6, period=30):
    """otpauth:// URI of a caddy-security TOTP secret, as the portal builds it.

    The portal uses the raw bytes of the secret string as the HMAC key and puts
    their unpadded base32 into the URI.
    """
    try:
        from urllib.parse import quote_plus
    except ImportError:  # pragma: no cover
        from urllib import quote_plus
    encoded = base64.b32encode(str(secret).encode('utf-8')).decode('ascii').rstrip('=')
    return 'otpauth://totp/%s?secret=%s&issuer=%s&algorithm=sha1&digits=%d&period=%d' % (
        quote_plus(str(label)), encoded, quote_plus(str(issuer)), int(digits), int(period))


def crpc_totp_code(secret, timestamp=None, digits=6, period=30):
    """The current TOTP code of a caddy-security secret (raw bytes as the key)."""
    import time
    counter = int((time.time() if timestamp is None else float(timestamp)) // int(period))
    digest = hmac.new(str(secret).encode('utf-8'), struct.pack('>Q', counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack('>I', digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(value % (10 ** int(digits))).zfill(int(digits))


# --------------------------------------------------------------------------
# REALITY keys
# --------------------------------------------------------------------------

def _reality_tags(profiles):
    """The tags of the REALITY inbounds of Xray configs, in order."""
    tags = []
    for profile in profiles or []:
        for inbound in (profile or {}).get('inbounds') or []:
            stream = (inbound or {}).get('streamSettings') or {}
            if stream.get('security') == 'reality' and inbound.get('tag') not in tags:
                tags.append(str(inbound['tag']))
    return tags


def _panel_reality_keys(panel_profiles):
    """{tag: privateKey} of the REALITY inbounds the panel's profiles hold."""
    keys = {}
    for profile in panel_profiles or []:
        config = (profile or {}).get('config') or {}
        if isinstance(config, str):
            try:
                config = json.loads(config)
            except ValueError:
                continue
        for inbound in config.get('inbounds') or []:
            stream = (inbound or {}).get('streamSettings') or {}
            if stream.get('security') != 'reality':
                continue
            key = str((stream.get('realitySettings') or {}).get('privateKey') or '')
            if inbound.get('tag') and X25519_KEY_RE.match(key):
                keys.setdefault(str(inbound['tag']), key)
    return keys


def _majority(keys):
    """The key most entries hold; the first one on a tie. None when empty."""
    keys = [k for k in keys if k]
    if not keys:
        return None
    return max(keys, key=lambda k: (keys.count(k), -keys.index(k)))


def crpc_reality_keys(base_profiles, panel_profiles, keypairs):
    """The value of vpn_server_remnawave_inbounds_private_keys.

    base_profiles:  vpn_server_remnawave_config_profiles_base ({inbounds}).
    panel_profiles: the config profiles the panel holds (GET /api/config-profiles).
    keypairs:       [{privateKey, publicKey}] the panel generated
                    (GET /api/system/tools/x25519/generate).

    The chain outbounds dial every REALITY inbound of the panel with one
    password (vpn_server_remnawave_xray_reality_password), so the inbounds
    share one key. Every REALITY tag of the base profiles keeps the key the
    panel holds for it (else the one most of its derived <tag>_<suffix>
    inbounds hold); the shared key, and `common`, is the one most of them
    hold, else a new one, and goes to every tag the panel has none for. A
    derived inbound holding a key other than its base tag's is listed too, so
    the panel keeps it.

    Returns {value: {common, specific: [{id, privateKey}]}, adopted: [tags],
    generated: [tags], mismatched: [tags whose key is not the shared one]}.
    """
    panel_keys = _panel_reality_keys(_plain(panel_profiles))
    pool = [str(k.get('privateKey') or '') for k in _plain(keypairs) or []]
    pool = [k for k in pool if X25519_KEY_RE.match(k) and k not in panel_keys.values()]
    base_tags = _reality_tags(_plain(base_profiles))
    held = {}
    for tag in base_tags:
        derived = sorted(t for t in panel_keys if t.startswith(tag + '_'))
        held[tag] = panel_keys.get(tag) or _majority([panel_keys[t] for t in derived])
    shared = _majority([held[t] for t in base_tags])
    if not shared:
        if not pool:
            raise AnsibleFilterError('crpc_reality_keys: the panel gave no usable keypair')
        shared = pool[0]
    specific, adopted, generated = [], [], []
    for tag in base_tags:
        key = held[tag] or shared
        (adopted if held[tag] else generated).append(tag)
        specific.append({'id': tag, 'privateKey': key})
        for t in sorted(t for t in panel_keys if t.startswith(tag + '_')):
            if panel_keys[t] != key:
                specific.append({'id': t, 'privateKey': panel_keys[t]})
                adopted.append(t)
    if shared not in panel_keys.values():
        generated.append('common')
    mismatched = [e['id'] for e in specific if e['privateKey'] != shared]
    return {'value': {'common': shared, 'specific': specific},
            'adopted': adopted, 'generated': generated, 'mismatched': mismatched}


# RFC 7748 X25519, for the public key of a private key: the controller needs no
# crypto library for it.
_P = 2 ** 255 - 19


def _x25519_base(scalar_bytes):
    k = bytearray(scalar_bytes)
    k[0] &= 248
    k[31] &= 127
    k[31] |= 64
    k = int.from_bytes(bytes(k), 'little')
    x1, x2, z2, x3, z3, swap = 9, 1, 0, 9, 1, 0
    for t in reversed(range(255)):
        bit = (k >> t) & 1
        swap ^= bit
        if swap:
            x2, x3, z2, z3 = x3, x2, z3, z2
        swap = bit
        a, b = (x2 + z2) % _P, (x2 - z2) % _P
        aa, bb = a * a % _P, b * b % _P
        e = (aa - bb) % _P
        c, d = (x3 + z3) % _P, (x3 - z3) % _P
        da, cb = d * a % _P, c * b % _P
        x3 = (da + cb) ** 2 % _P
        z3 = x1 * (da - cb) ** 2 % _P
        x2 = aa * bb % _P
        z2 = e * (aa + 121665 * e) % _P
    if swap:
        x2, z2 = x3, z3
    return (x2 * pow(z2, _P - 2, _P) % _P).to_bytes(32, 'little')


def crpc_x25519_public(private_key):
    """The base64url (unpadded) public key of a base64url X25519 private key,
    as Xray's `x25519 -i` prints it."""
    key = str(private_key or '')
    if not X25519_KEY_RE.match(key):
        raise AnsibleFilterError('crpc_x25519_public: not an X25519 private key')
    raw = base64.urlsafe_b64decode(key.rstrip('=') + '=')
    return base64.urlsafe_b64encode(_x25519_base(raw)).decode('ascii').rstrip('=')


def crpc_reality_password(keys, base_profiles):
    """The REALITY password the chain outbounds dial the panel's inbounds with.

    keys:          vpn_server_remnawave_inbounds_private_keys.
    base_profiles: vpn_server_remnawave_config_profiles_base.

    The public key of the key most REALITY base tags resolve to (their
    `specific` entry, else `common`). Returns {password, mismatched: [base tags
    with another key, which the chain outbounds cannot reach]}.
    """
    keys = _plain(keys) or {}
    specific = dict((str(e.get('id')), str(e.get('privateKey') or ''))
                    for e in keys.get('specific') or [] if isinstance(e, dict))
    common = str(keys.get('common') or '')
    resolved = [(tag, specific.get(tag) or common) for tag in _reality_tags(_plain(base_profiles))]
    shared = _majority([k for _, k in resolved]) or common
    if not shared:
        raise AnsibleFilterError('crpc_reality_password: vpn_server_remnawave_inbounds_private_keys has no key')
    return {'password': crpc_x25519_public(shared),
            'mismatched': [tag for tag, key in resolved if key != shared]}


class FilterModule(object):
    """Filters of configure_remnawave_panel_credentials."""

    def filters(self):
        return {
            'crpc_pending': crpc_pending,
            'crpc_set_items': crpc_set_items,
            'crpc_consumer_catalog': crpc_consumer_catalog,
            'crpc_token_uuid': crpc_token_uuid,
            'crpc_stale_panel_tokens': crpc_stale_panel_tokens,
            'crpc_node_secret_stale': crpc_node_secret_stale,
            'crpc_caddy_absent_keys': crpc_caddy_absent_keys,
            'crpc_runtime_vars': crpc_runtime_vars,
            'crpc_fill_files': crpc_fill_files,
            'crpc_bcrypt_verify': crpc_bcrypt_verify,
            'crpc_caddy_admin': crpc_caddy_admin,
            'crpc_caddy_update': crpc_caddy_update,
            'crpc_totp_uri': crpc_totp_uri,
            'crpc_totp_code': crpc_totp_code,
            'crpc_reality_keys': crpc_reality_keys,
            'crpc_reality_password': crpc_reality_password,
            'crpc_x25519_public': crpc_x25519_public,
        }
