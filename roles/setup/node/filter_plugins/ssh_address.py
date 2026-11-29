"""Validate and normalize inventory SSH addresses, without resolving DNS."""

import ipaddress
import re


_DNS_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


def normalize_ssh_address(value):
    if not isinstance(value, str) or not value or "%" in value:
        return ""
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        # A trailing dot on a fully qualified name is meaningful to the
        # resolver: keep it and don't confuse an invalid numeric IP with DNS.
        name = value.lower()
        bare = name.removesuffix(".")
        if len(bare) <= 253 and not re.fullmatch(r"[0-9.]+", bare):
            if all(_DNS_LABEL.fullmatch(label) for label in bare.split(".")):
                return name
        return ""


class FilterModule:
    def filters(self):
        return {"setup_node_normalize_ssh_address": normalize_ssh_address}
