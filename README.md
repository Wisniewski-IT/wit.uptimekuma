# wit.uptimekuma

An Ansible role that manages Uptime Kuma monitors through the
`uptime-kuma-api` Python library and its Socket.IO API.

The role does not install Uptime Kuma. It creates a Python virtual environment
on the Ansible controller, installs the API client there, and applies a list of
monitor definitions to an existing Uptime Kuma instance.

Use the wit.docker_apps role to deploy Uptime Kuma.
#TODO: add link

## Requirements

- Ansible with the modules used by the role, including `command`, `copy`,
  `include_role`, `meta`, `pip`, and `set_fact`.
- Python 3 and the `venv` module available on the Ansible controller.
- Permission to create the virtual environment, install its Python package,
  and write temporary files on the controller.
- A reachable Uptime Kuma instance and valid Uptime Kuma username/password
  credentials.
- The `wit.dnstools` role in the parent repository unless the DNS check is
  disabled with `common_skip_dns_check: true`.

The role metadata declares no dependencies, but the default task path includes
`wit.dnstools`'s `checkhostip` task file. That DNS check uses repository-level
variables such as `hostip`.

## Basic usage

Include the role in a play and define the Uptime Kuma URL and monitor list in
`host_vars` or `group_vars`:

```yaml
- name: Manage Uptime Kuma monitors
  hosts: monitored_hosts
  gather_facts: false
  roles:
    - wit.uptimekuma
```

```yaml
common_skip_dns_check: true
uptimekuma_url: "https://uptimekuma.example.com"
uptimekuma_username: "{{ vault_uptimekuma_username }}"
uptimekuma_password: "{{ vault_uptimekuma_password }}"

uptimekuma_monitors:
  - name: "Homepage"
    type: "http"
    url: "https://www.example.com/"
    interval: 60
    maxretries: 3
    retryInterval: 20
```

The role's monitor management path is included only when both
`uptimekuma_url` and `uptimekuma_monitors` are defined. Store the username and
password in Ansible Vault-backed variables. The role requires username/password
login; it does not use the `uptimekuma_api_key` variable described by the old
README.

## Execution flow

The default task entry point:

1. Includes `wit.dnstools`'s `checkhostip` task unless
   `common_skip_dns_check` is true.
2. Includes `manage-monitors.yml` only when both required monitor-management
   variables are defined.
3. Creates or reuses a virtual environment on `localhost`.
4. Installs the `uptime-kuma-api` package into that virtual environment.
5. Writes the monitor list to a mode `0600` JSON file on `localhost`.
6. Copies the helper script to `localhost` with mode `0750`.
7. Runs the helper once on `localhost` to log in and apply the monitor list.

All monitor-management tasks use `run_once: true`, so only one inventory host
processes the monitor list. The temporary payload filename contains the
`inventory_hostname` of the host selected for the run.

If the URL or monitor list is absent, monitor management is not included. The
`meta: end_host` task in `manage-monitors.yml` is a defensive check for direct
inclusion of that task file; it is not reached by the normal `main.yml`
conditions when either variable is missing.

## Variables

The role has no defaults in `defaults/main.yml`. The following variables are
read by the role or its helper.

| Variable | Effective behavior | Description |
| --- | --- | --- |
| `uptimekuma_url` | Required for inclusion | Uptime Kuma base URL passed to the helper. |
| `uptimekuma_monitors` | Required for inclusion | List of monitor dictionaries written to JSON. |
| `uptimekuma_username` | Required by helper | Username exported as `UPTIMEKUMA_USERNAME`. |
| `uptimekuma_password` | Required by helper | Password exported as `UPTIMEKUMA_PASSWORD`. Store in Vault. |
| `uptimekuma_validate_certs` | Defaults to `true` through `default(true)` | When false, passes `--no-verify` to the helper. |
| `uptimekuma_timeout` | Defaults to `600` through `default(600)` | API client timeout exported as `UPTIMEKUMA_TIMEOUT`. |
| `uptimekuma_venv_path` | Defaults to `~/.cache/uptimekuma-venv` through `default(...)` | Controller-side Python virtual-environment path. |
| `wit_devmode` | Defaults to false through `default(false)` | When false, hides the monitor-management command with `no_log`; when true, disables that `no_log`. |
| `common_skip_dns_check` | Defaults to false through `default(false)` | Skips the included `wit.dnstools` host-IP check when true. |
| `hostip` | Read by the included DNS task | Expected DNS A-record address when the DNS check is active. |

The helper also reads the following environment variables, set by the role:

- `UPTIMEKUMA_USERNAME`
- `UPTIMEKUMA_PASSWORD`
- `UPTIMEKUMA_TIMEOUT`

The helper accepts `--url`, `--no-verify`, and `--monitors-file` arguments. Its
`--username` and `--password` CLI arguments exist but are not supplied by the
Ansible task.

## Monitor schema

Each `uptimekuma_monitors` item must contain a non-empty `name`. The helper
looks for an existing monitor by exact name before deciding whether to add or
remove it. Existing monitors are never edited; manual changes in Uptime Kuma
are preserved. To replace an existing monitor from the inventory definition,
set `force: true` on that entry.

The helper reads these fields:

| Field | Default/behavior | Used for |
| --- | --- | --- |
| `name` | Required | Exact-name matching and monitor name. |
| `type` | Unknown or empty values fall back to HTTP | Monitor type mapping. |
| `description` | Omitted when absent | Common API argument. |
| `interval` | `60` | Common API argument. |
| `retryInterval` | Omitted when absent | Common API argument. |
| `resendInterval` | Omitted when absent | Common API argument. |
| `maxretries` | `0` | Common API argument. |
| `upsideDown` | `false` | Common API argument. |
| `notificationIDList` | Omitted when absent | Existing Uptime Kuma notification IDs. |
| `parent` | Omitted when `null` or absent | Group parent ID when non-null. |
| `url` | Omitted when absent | HTTP and keyword monitors. |
| `expiryNotification` | `false` | HTTP/keyword API argument. |
| `keyword` | Omitted when absent | Keyword monitors. |
| `hostname` | Omitted when absent | DNS and TCP port monitors. |
| `port` | Omitted when absent | TCP port monitors. |
| `dns_resolve_server` | Omitted when absent | DNS monitors. |
| `dns_resolve_type` | Omitted when absent | DNS monitors. |
| `docker_container` | Omitted when absent | Docker monitors. |
| `docker_host` | Omitted when absent | Docker monitors. |
| `state` | Normal create-only behavior unless removal value | Removal mode when `remove`, `absent`, or `deleted`. |
| `remove` | False unless truthy | Removal mode when true. |
| `force` | False unless truthy | Delete and recreate an existing same-name monitor. |

The helper removes all `None` values from the API keyword arguments. This means
`parent: null` does not send a null parent when a monitor is created; it cannot
be used to clear a monitor's parent.

### Monitor type mapping

The helper maps type strings case-insensitively:

| Input type | API type |
| --- | --- |
| `http`, `https`, `http(s)` | `MonitorType.HTTP` |
| `keyword` | `MonitorType.KEYWORD` |
| `dns` | `MonitorType.DNS` |
| `docker` | `MonitorType.DOCKER` |
| `ping` | `MonitorType.PING` |
| `port` | `MonitorType.PORT` |
| `group` | `MonitorType.GROUP` |
| Any other value | `MonitorType.HTTP` |

The helper does not pass a `port` field, certificate-specific fields, or other
Uptime Kuma monitor-specific fields that are not listed above. A `port` monitor
type is recognized, but its port value cannot be configured by this role's
current helper.

## Examples

### HTTP monitor

```yaml
uptimekuma_monitors:
  - name: "Homepage"
    type: "http"
    url: "https://www.example.com/"
    description: "Public website"
    interval: 60
    retryInterval: 20
    maxretries: 3
    upsideDown: false
```

### Keyword monitor

```yaml
uptimekuma_monitors:
  - name: "Documentation keyword"
    type: "keyword"
    url: "https://docs.example.com/"
    keyword: "Getting Started"
    interval: 120
```

### DNS, Docker, and notification references

```yaml
uptimekuma_monitors:
  - name: "DNS A record"
    type: "dns"
    hostname: "www.example.com"
    dns_resolve_server: "8.8.8.8"
    dns_resolve_type: "A"
    interval: 60

  - name: "webapp container"
    type: "docker"
    docker_container: "webapp"
    docker_host: "unix:///var/run/docker.sock"
    interval: 60

  - name: "API backend"
    type: "http"
    url: "https://api.example.com/health"
    notificationIDList:
      - 1
      - 2
```

The referenced notification IDs must already exist in Uptime Kuma. The role
only passes the list to the API; it does not create notification channels.

## Creating, removing, and recreating monitors

### Create-only behavior

For each item, the helper calls `get_monitors()` and matches the first existing
monitor whose `name` equals the requested name exactly. If no monitor exists,
it creates one with `add_monitor()`. If a monitor already exists, the helper
leaves it unchanged, including all manual Uptime Kuma settings.

The Ansible command has no explicit `changed_when`, so a successful helper run
is normally reported as changed even when every existing monitor is preserved.

### Removal

Set `state` to `remove`, `absent`, or `deleted`, or set `remove: true`:

```yaml
uptimekuma_monitors:
  - name: "legacy-service"
    state: absent
```

If a same-name monitor exists, the helper obtains its `id` or `_id` and calls
`delete_monitor()`. If it does not exist, removal is a no-op. An existing
monitor without either identifier raises an API exception.

### Forced recreation

Set `force: true` to delete the same-name monitor and then create it again:

```yaml
uptimekuma_monitors:
  - name: "Homepage"
    type: "http"
    url: "https://www.example.com/"
    force: true
```

Force recreation also requires an `id` or `_id` on the existing monitor. The
operation is destructive for that monitor and is the only way to replace an
existing monitor from the inventory definition.

## Credentials and TLS

Credentials are passed to the controller-side helper through environment
variables and are required for Socket.IO login. The helper raises an error when
either username or password is missing.

The role hides the final command and its environment with `no_log` unless
`wit_devmode` is true. Do not enable development mode during sensitive runs.
The monitor JSON payload is written to `/tmp` with mode `0600`, but the role
does not remove the temporary JSON or helper files after completion.

Certificate validation is enabled unless `uptimekuma_validate_certs` is false.
In that case the helper API client is created with SSL verification disabled.
Use this only when the Uptime Kuma endpoint requires it and the risk is
understood.

## Execution and delegation

The monitor-management tasks execute on `localhost` through `delegate_to` and
`run_once`. The target host still runs the default role task that includes the
DNS check unless `common_skip_dns_check` is true.

The role does not install a Uptime Kuma service, container, database, reverse
proxy, or notification channel. It only manages monitors through the existing
Socket.IO API endpoint.

## Tags and handlers

The role defines no task tags and no functional handlers. `handlers/main.yml`
contains only its header comment. Monitor management cannot be selected with a
role-specific tag; use the role variables and normal task selection instead.

## Testing and safe validation

The repository includes a Docker-based Molecule scenario using
`geerlingguy/docker-ubuntu2204-ansible:latest`. Its converge file defaults to a
role name of `wit.ansible-tpl`, and its verify file only performs a no-op debug
and `assert: true`; it does not test Uptime Kuma API behavior.

The Molecule dependency file lists these collections with minimum versions:

- `community.general >=8.0.0`
- `community.crypto >=2.17.0`
- `community.docker >=3.10.2`
- `ansible.posix >=1.4.0`

Safe checks that do not run a playbook include:

```text
yamllint .
ansible-lint .
```

The Makefile's `lint` target runs those same two commands. Do not run
`molecule test`, `molecule converge`, or any Ansible playbook for a
documentation-only change.

## Limitations and known discrepancies

- The previous README described an HTTP `/api/monitor` endpoint and API-key
  authentication, but the implementation uses `uptime-kuma-api` and username/
  password Socket.IO login.
- The role has no defaults in `defaults/main.yml`; all monitor and connection
  variables are external inputs or task-level fallbacks.
- The old documentation claimed `parent: null` removes a monitor from a group,
  but `None` values are removed before monitor creation, so no null parent is
  sent.
- Monitor processing is exact-name based and only the first existing same-name
  monitor is handled.
- All monitor-management tasks are `run_once`, so multiple inventory hosts do
  not each apply their own monitor list.
- Temporary controller files are not cleaned up.
- The role's Molecule converge and legacy template content do not exercise the
  current role implementation.
- `README.de.md` is a separate German/template document and was not treated as
  the source of truth for the implementation.
