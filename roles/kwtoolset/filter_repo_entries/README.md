# filter_repo_entries

Validates a list of repository entries and publishes the ones that apply to
the current host as a fact. Used by `install_packages_extrepo`,
`install_packages_ppa` and `install_packages_apt_extra`.

```yaml
- name: Select entries for this host
  ansible.builtin.include_role:
    name: kwtoolset/filter_repo_entries
  vars:
    filter_repo_entries_list: "{{ my_list }}"
    filter_repo_entries_label: my_list
    filter_repo_entries_fact: my_selected
```

Entry schema:

```yaml
- type: registry        # or: package
  name: some-registry   # registry name, or the APT package name
  registry: some-repo   # type: package only, required there
  conditions:           # optional, all must hold (AND)
    - os: ubuntu        # matched against ansible_distribution, case-insensitive
      up_to: 24.04      # optional, inclusive
      start_from: 22.04 # optional, inclusive
```

- Invalid entries fail the play with every problem listed.
- An entry without `conditions` applies to every host.
- A condition whose `os` differs from the host fails, so two conditions for
  different OSes (or disjoint ranges of one OS) never apply together.
- Versions compare against the host version cut to the bound's length, so
  `up_to: 12` covers Debian 12.x. Unquoted `26.10` (the float 26.1 in YAML) is
  read as `26.10`.
- Distribution facts are gathered if the play did not gather them.

Variables are in `defaults/main.yml`.
