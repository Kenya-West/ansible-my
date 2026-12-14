"""Turn the controller's eget installed.toml into the host's.

eget records where it put each package (extracted_files, options.output). On
the controller that is the cache's staging directory; on the host the binaries
end up in eget_host_bin_dir, or in the package's dest_loc. The file is edited
as text, one package block at a time, so that everything else in it (dates,
arrays, keys of newer eget releases) is kept exactly as eget wrote it.
"""

import re

# "  [installed.fzf]", "  [installed.fzf.options]", '[installed."a-b"]'
_BLOCK_HEADER = re.compile(r'^\s*\[installed\.(?:"([^"]+)"|([A-Za-z0-9_-]+))')


def _split_blocks(text):
    """Return (preamble lines, [(name, lines)]) in file order; sub-tables of a
    package belong to its block."""
    preamble = []
    blocks = []
    for line in (text or '').splitlines():
        match = _BLOCK_HEADER.match(line)
        if match:
            name = match.group(1) or match.group(2)
            if not blocks or blocks[-1][0] != name:
                blocks.append((name, []))
        if blocks:
            blocks[-1][1].append(line)
        else:
            preamble.append(line)
    return preamble, blocks


def _package_name(pkg):
    """The package's name in eget.toml: mirrors templates/eget.toml.j2."""
    if pkg.get('bin_name') is not None:
        return str(pkg['bin_name'])
    if pkg.get('file') is not None:
        return str(pkg['file'])
    return str(pkg['repo']).split('/')[-1].split('.')[0]


def eget_installed_for_host(controller_text, host_text, staging_dir, packages, default_dest):
    """Rewrite staging_dir in controller_text to each package's directory on
    the host and merge the result into host_text.

    packages is packages_binary_list: a package with a dest_loc is moved there
    (tasks/place_binaries.yml), the others stay in default_dest. Packages the
    host has and the controller does not (eget itself, packages installed by
    other means) are kept; the others are replaced by the controller's block.
    """
    staging = re.compile('"' + re.escape(str(staging_dir).rstrip('/')) + '(?=["/])')
    default_dest = str(default_dest).rstrip('/')
    dest_of = {}
    for pkg in packages or []:
        if pkg.get('dest_loc') is not None:
            dest_of[_package_name(pkg)] = str(pkg['dest_loc']).rstrip('/')

    _, new_blocks = _split_blocks(controller_text)
    rewritten = {}
    order = []
    for name, lines in new_blocks:
        dest = dest_of.get(name, default_dest)
        rewritten[name] = [staging.sub(lambda _m: '"' + dest, line) for line in lines]
        order.append(name)

    host_preamble, host_blocks = _split_blocks(host_text)
    out = [line for line in host_preamble if line.strip()] or ['[installed]']
    seen = set()
    for name, lines in host_blocks:
        if name in rewritten:
            if name not in seen:
                out.extend(rewritten[name])
                seen.add(name)
        else:
            out.extend(lines)
    for name in order:
        if name not in seen:
            out.extend(rewritten[name])
            seen.add(name)
    return '\n'.join(out) + '\n'


class FilterModule(object):
    def filters(self):
        return {'eget_installed_for_host': eget_installed_for_host}
