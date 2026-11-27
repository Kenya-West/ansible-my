# -*- coding: utf-8 -*-
"""Filters of configure_remnawave_panel_credentials.

- crpc_pending: which entries of the secret catalog still need a value;
- crpc_fill_files: write values into the host_vars files that define them,
  in place, so comments and layout stay as they are;
- crpc_runtime_vars: the same values as variables for the rest of the run;
- crpc_caddy_admin / crpc_caddy_update: read and edit the users.json of the
  caddy-security local identity store (go-authcrunch 1.0.x);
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
KINDS = ('default', 'generated', 'panel_token', 'caddy_key', 'caddy_mfa', 'node_secret')


def _missing(value):
    """Whether a variable value still needs filling."""
    if value is None:
        return True
    if isinstance(value, str):
        stripped = value.strip()
        return not stripped or bool(PLACEHOLDER_RE.match(stripped))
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

def crpc_pending(catalog, values, kinds=None, renew_kinds=None):
    """The catalog entries whose variable is empty, null or a placeholder.

    catalog: list of entries, see defaults/main.yml.
    values:  the host's variables: hostvars[inventory_hostname]. Only the
             values looked at are templated, so list items whose other keys
             resolve only in another context (current_index) do no harm.
    kinds:   only these kinds (all by default).
    renew_kinds: kinds whose values are replaced even when they are set
             (after the panel database was wiped, its tokens are void).

    Returns flat items: {id, path, kind, label, var, generate, value, name,
    comment}. `generate` is the entry's generator options with `name` set to
    the item id, ready for setup/common's generate_passwords.yml. `path` is [var] or [var, index, key]; `name` and `comment` have
    {label} replaced by the list item's `name` (its index when it has none).
    """
    if not isinstance(catalog, list):
        raise AnsibleFilterError('crpc_pending: catalog must be a list')
    if values is None:
        values = {}
    wanted = set(kinds) if kinds else set(KINDS)
    renew = set(renew_kinds or [])
    pending = []
    for number, entry in enumerate(catalog):
        kind = entry.get('kind')
        if kind not in KINDS:
            raise AnsibleFilterError('crpc_pending: entry %s has unknown kind %r' % (entry.get('var'), kind))
        if kind not in wanted:
            continue
        var = entry['var']
        current = values[var] if var in values else None
        base = {
            'kind': kind,
            'var': var,
            'value': entry.get('value'),
            'renew': kind in renew,
        }
        generate = _plain(entry.get('generate') or {})
        if not entry.get('key'):
            if kind in renew or _missing(current):
                item = dict(base, path=[var], label=var, id='%d' % number,
                            name=entry.get('name'), comment=entry.get('comment'),
                            generate=dict(generate, name='%d' % number))
                pending.append(item)
            continue
        # One value per item of a list variable.
        if current is None or current == '':
            continue
        if not isinstance(current, list):
            raise AnsibleFilterError('crpc_pending: %s must be a list for key %s' % (var, entry['key']))
        for index, list_item in enumerate(current):
            if not isinstance(list_item, dict):
                continue
            requires = entry.get('requires')
            if requires and _missing(list_item.get(requires)):
                continue
            if kind not in renew and not _missing(list_item.get(entry['key'])):
                continue
            label = str(list_item.get('name') or index)
            fmt = {'label': label, 'index': index}
            pending.append(dict(
                base,
                path=[var, index, entry['key']],
                label='%s[%s].%s' % (var, label, entry['key']),
                id='%d_%d' % (number, index),
                generate=dict(generate, name='%d_%d' % (number, index)),
                name=(entry.get('name') or '').format(**fmt)[:30] or None,
                comment=(entry.get('comment') or '').format(**fmt) or None,
            ))
    return pending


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


def crpc_fill_files(files, items, default_file):
    """Fill values into the files that define their variables.

    files:        {path: text} of every host_vars file of the host.
    items:        [{path: [var] | [var, index, key], value, force}]; force
                  allows replacing a value that is set.
    default_file: where a top-level variable no file defines is appended.

    Returns {path: new text} for the files that change. Fails when a variable
    is defined in more than one file, or when the target already holds a real
    value: the caller only fills what is missing.
    """
    texts = dict((p, t if isinstance(t, str) else str(t)) for p, t in (files or {}).items())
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
        quoted = _yaml_scalar(str(item['value']))
        force = bool(item.get('force'))
        label = '.'.join(str(p) for p in path)
        owners = [p for p in sorted(texts) if var in keys_of(p)]
        if len(owners) > 1:
            raise AnsibleFilterError(
                'crpc_fill_files: %s is defined in more than one file: %s' % (var, ', '.join(owners)))
        if not owners:
            if len(path) > 1:
                raise AnsibleFilterError('crpc_fill_files: no host_vars file defines %s' % var)
            appends.setdefault(default_file, []).append('%s: %s\n' % (var, quoted))
            continue
        owner = owners[0]
        key_node, value_node = keys_of(owner)[var]
        if len(path) == 1:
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
        'comments': [k.get('comment') for k in admin.get('api_keys') or []],
        'totp_secrets': _totp_secrets(admin),
    }


def crpc_caddy_update(doc, username=None, password=None, keys=None, mfa_secret=None):
    """users.json with the admin's username, password and API keys updated.

    username: set the admin's username when it differs.
    password: set the admin's password when it does not match.
    keys:     [{key, comment}]: each key is added to the admin; any key with
              the same comment is removed first, so a rerun replaces a key it
              could not record.
    mfa_secret: make sure the admin has a TOTP authenticator with this
              secret; when it has none, one is added with the comment
              `ansible` (replacing an older `ansible` one). Others stay.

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
        prefixes = set(k.get('prefix') for u in users for k in u.get('api_keys') or [])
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


class FilterModule(object):
    """Filters of configure_remnawave_panel_credentials."""

    def filters(self):
        return {
            'crpc_pending': crpc_pending,
            'crpc_runtime_vars': crpc_runtime_vars,
            'crpc_fill_files': crpc_fill_files,
            'crpc_bcrypt_verify': crpc_bcrypt_verify,
            'crpc_caddy_admin': crpc_caddy_admin,
            'crpc_caddy_update': crpc_caddy_update,
            'crpc_totp_uri': crpc_totp_uri,
            'crpc_totp_code': crpc_totp_code,
        }
