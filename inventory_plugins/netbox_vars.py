# -*- coding: utf-8 -*-
# SPDX-License-Identifier: MIT
"""netbox.netbox.nb_inventory that can read variables of the project.

Ansible parses an inventory before it loads any group_vars, so the options of
nb_inventory cannot use them: `token: {value: "{{ netbox_token }}"}` renders
empty and NetBox answers 403. This plugin is nb_inventory with one addition:
before the options are templated it loads the variable files listed in
`vars_files` (relative to the inventory file), so the token can live in
inventory/group_vars like every other secret. Extra vars (-e) still win.

It also retries a request whose connection fails (TLS EOF, reset, timeout):
NetBox Cloud now and then drops one of the parallel lookups, and nb_inventory
fails the whole inventory on the first such error. HTTP error responses are
not retried.
"""

from __future__ import annotations

import http.client
import os
import time
import urllib.error

import yaml

from ansible.errors import AnsibleParserError
from ansible.utils.vars import combine_vars
from ansible_collections.netbox.netbox.plugins.inventory import nb_inventory as _nb

_doc = yaml.safe_load(_nb.DOCUMENTATION)
_doc["name"] = "netbox_vars"
_doc["short_description"] = "NetBox inventory reading the token from inventory variables"
_doc["description"] = [
    "netbox.netbox.nb_inventory, with the variable files of O(vars_files) loaded before "
    "its options are templated, so that O(token) can be a variable such as C({{ netbox_token }}).",
]
_doc.pop("author", None)
_doc["options"]["plugin"]["choices"] = ["netbox_vars"]
_doc["options"]["vars_files"] = {
    "description": [
        "Variable files or directories, relative to the inventory file, loaded before the options "
        "are templated. Directories are read recursively (*.yml, *.yaml, *.json), like group_vars.",
        "Extra vars (-e) win over them. A path that does not exist is skipped.",
    ],
    "type": "list",
    "elements": "path",
    "default": ["group_vars/all"],
}
_doc["options"]["fetch_retries"] = {
    "description": [
        "How many times a request is retried when its connection fails "
        "(TLS EOF, connection reset, timeout). HTTP error responses are not retried.",
    ],
    "type": "int",
    "default": 4,
}
_doc["options"]["fetch_retry_delay"] = {
    "description": ["Seconds before the first retry; each next retry waits twice as long."],
    "type": "float",
    "default": 1.0,
}
DOCUMENTATION = yaml.safe_dump(_doc, sort_keys=False)
EXAMPLES = r"""
# inventory/production.yml; the token is in inventory/group_vars/all/.../netbox.yaml
plugin: netbox_vars
api_endpoint: https://netbox.example.com
token:
  type: Bearer
  value: "{{ netbox_token }}"
"""

_EXTENSIONS = (".yml", ".yaml", ".json")


class InventoryModule(_nb.InventoryModule):
    NAME = "netbox_vars"

    def verify_file(self, path):
        return super(_nb.InventoryModule, self).verify_file(path) and path.endswith((".yml", ".yaml"))

    def _fetch_information(self, url):
        retries = max(0, self.get_option("fetch_retries"))
        delay = self.get_option("fetch_retry_delay")
        for attempt in range(retries + 1):
            try:
                return super()._fetch_information(url)
            except urllib.error.HTTPError:
                raise
            except (urllib.error.URLError, http.client.HTTPException, ConnectionError, TimeoutError) as e:
                if attempt >= retries:
                    raise
                self.display.warning(
                    f"NetBox request failed ({e}), retry {attempt + 1}/{retries}: {url}")
                time.sleep(delay * 2 ** attempt)

    def _read_config_data(self, path):
        config = super()._read_config_data(path)
        base = os.path.dirname(os.path.abspath(path))
        loaded = {}
        for entry in self.get_option("vars_files") or []:
            target = entry if os.path.isabs(entry) else os.path.join(base, entry)
            for file_path in self._var_files(target):
                # cache='none': the loader's file cache is shared with the group_vars
                # vars plugin, and entries stored here are served to it later.
                data = self.loader.load_from_file(file_path, cache="none", unsafe=False)
                if data is None:
                    continue
                if not isinstance(data, dict):
                    raise AnsibleParserError(f"{file_path} must hold a mapping of variables.")
                loaded = combine_vars(loaded, data)
        self._vars = combine_vars(loaded, self._vars or {})
        return config

    @staticmethod
    def _var_files(target):
        if os.path.isfile(target):
            return [target]
        if not os.path.isdir(target):
            return []
        found = []
        for root, dirs, files in os.walk(target):
            dirs[:] = sorted(d for d in dirs if not d.startswith("."))
            found.extend(os.path.join(root, f) for f in sorted(files)
                         if f.endswith(_EXTENSIONS) and not f.startswith("."))
        return found
