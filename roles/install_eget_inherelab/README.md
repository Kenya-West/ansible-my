Role Name
=========

A brief description of the role goes here.

Requirements
------------

Any pre-requisites that may not be covered by Ansible itself or the role should be mentioned here. For instance, if the role uses the EC2 module, it may be a good idea to mention in this section that the boto package is required.

Role Variables
--------------

| Variable | Default | Meaning |
| --- | --- | --- |
| `eget_inherelab_version` | `""` | Release tag to install. Empty: the latest release, kept up to date with `eget update`. A set tag is installed as is and never self-updated. |
| `eget_inherelab_version_without_avx` | `v1.15.2` | Used instead of the latest release on x86_64 CPUs without AVX, where the amd64 builds from v1.16.0 on crash with SIGILL. Set it to `""` to try the latest release again. |
| `eget_inherelab_timeout_seconds` | `45` | Time limit for the install script and for `eget update` / `eget install`. |

Dependencies
------------

A list of other roles hosted on Galaxy should go here, plus any details in regards to parameters that may need to be set for other roles, or variables that are used from other roles.

Example Playbook
----------------

Including an example of how to use your role (for instance, with variables passed in as parameters) is always nice for users too:

    - hosts: servers
      roles:
         - { role: username.rolename, x: 42 }

License
-------

BSD

Author Information
------------------

An optional section for the role authors to include contact information, or a website (HTML is not allowed).
