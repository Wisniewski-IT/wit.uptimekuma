# wit.uptimekuma: AI implementation guide

This document is operational guidance for AI agents modifying the role. The
Ansible tasks and `files/manage_monitors.py` are the source of truth. Read them
before changing documentation or behavior. Do not infer support from the old
README or from Uptime Kuma's broader API.

## Role boundary

The role manages existing Uptime Kuma monitors through the Python
`uptime-kuma-api` Socket.IO client. It does not install or configure Uptime
Kuma. It:

- Optionally runs the repository's `wit.dnstools` host-IP check.
- Creates a controller-side Python virtual environment.
- Installs `uptime-kuma-api` into that environment.
- Serializes `uptimekuma_monitors` to a controller-side JSON file.
- Logs into Uptime Kuma with username/password credentials.
- Finds monitors by exact name and adds, edits, removes, or recreates them.

It does not manage notification channels, Uptime Kuma services, containers,
databases, reverse proxies, or arbitrary Uptime Kuma fields not forwarded by the
helper.

## Source-of-truth map

| Behavior | Source |
| --- | --- |
| Main role flow | `tasks/main.yml` |
| Controller environment and helper execution | `tasks/manage-monitors.yml` |
| Monitor matching and API calls | `files/manage_monitors.py` |
| Role defaults | `defaults/main.yml` |
| Role variables | `vars/main.yml` |
| Role metadata | `meta/main.yml` |
| DNS check integration | Included `wit.dnstools` `checkhostip` task |
| Molecule setup and verification | `molecule/default/` |
| Lint shortcuts | `Makefile` |
| Local contribution rules | `.windsurfrules` |

`defaults/main.yml` and `vars/main.yml` contain no configurable defaults or
variables. `handlers/main.yml` contains no functional handlers. There are no
role-local plugins, filters, lookup files, or additional templates beyond the
template inventory comment.

## Task graph and gates

`tasks/main.yml` has two operations:

1. Include `wit.dnstools` with `tasks_from: checkhostip` unless
   `common_skip_dns_check | default(false) | bool` is true.
2. Include `manage-monitors.yml` only when both `uptimekuma_url` and
   `uptimekuma_monitors` are defined.

`manage-monitors.yml` contains a defensive `meta: end_host` task for missing
variables, but normal `main.yml` inclusion prevents that task from being reached
when either variable is absent.

The monitor-management tasks use `delegate_to: localhost` and `run_once: true`.
The first inventory host that reaches the task supplies `inventory_hostname` for
the temporary monitor JSON filename. In a multi-host play, do not assume each
host's monitor list is applied independently.

## Required inputs and task-level fallbacks

Required for monitor management:

- `uptimekuma_url`
- `uptimekuma_monitors`
- `uptimekuma_username`
- `uptimekuma_password`

The first two gate inclusion. The latter two default to empty strings in the
Ansible environment, but the Python helper rejects empty credentials before
login. Store credentials in Vault-backed inventory variables.

Task-level fallbacks:

| Variable | Fallback in task/helper | Usage |
| --- | --- | --- |
| `uptimekuma_venv_path` | `~/.cache/uptimekuma-venv` | Controller virtualenv path. |
| `uptimekuma_validate_certs` | `true` | Omits `--no-verify` when true. |
| `uptimekuma_timeout` | `600` in Ansible environment; helper uses `120` only if environment is absent | Uptime Kuma API client timeout. |
| `wit_devmode` | `false` | Enables command logging by disabling `no_log`. |
| `common_skip_dns_check` | `false` | Controls the included DNS task. |
| `hostip` | No role default | Consumed by the included DNS check. |

Ansible sets these environment variables for the helper:

- `UPTIMEKUMA_USERNAME`
- `UPTIMEKUMA_PASSWORD`
- `UPTIMEKUMA_TIMEOUT`

The role passes `--url`, optional `--no-verify`, and `--monitors-file`. The
helper also defines `--username` and `--password` arguments, but the role does
not pass them; environment variables are the actual credential path.

## Controller side effects

When monitor management runs, the role on `localhost`:

1. Runs `python3 -m venv <uptimekuma_venv_path>` with `creates` pointing to
   `<path>/bin/python`.
2. Installs `uptime-kuma-api` into that virtualenv with the Ansible `pip` module.
3. Writes `/tmp/uptimekuma_monitors_<inventory_hostname>.json` mode `0600`.
4. Copies `files/manage_monitors.py` to `/tmp/uptimekuma_manage_monitors.py`
   mode `0750`.
5. Runs the virtualenv Python helper.

The role does not remove either temporary file. The JSON file contains the
configured monitor payload and must be treated as potentially sensitive.

## Monitor input contract

Each monitor dictionary must contain a non-empty `name`. The helper calls
`api.get_monitors()` for every item and selects the first record whose `name`
exactly equals the requested name. It obtains an existing ID from `id` or
`_id`; operations needing an ID fail if neither field exists.

The helper forwards these keys into `common_kwargs`:

- `type`
- `name`
- `description`
- `interval`, default `60`
- `retryInterval`
- `resendInterval`
- `maxretries`, default `0`
- `upsideDown`, default `false`
- `notificationIDList`
- `parent`
- `url`
- `expiryNotification`, default `false`
- `keyword`
- `hostname`
- `dns_resolve_server`
- `dns_resolve_type`
- `docker_container`
- `docker_host`

All `None` values are filtered out before the API call. This means explicit
`parent: null` cannot clear a parent during an edit.

The type conversion is case-insensitive:

- `http`, `https`, and `http(s)` -> `MonitorType.HTTP`
- `keyword` -> `MonitorType.KEYWORD`
- `dns` -> `MonitorType.DNS`
- `docker` -> `MonitorType.DOCKER`
- `ping` -> `MonitorType.PING`
- `port` -> `MonitorType.PORT`
- `group` -> `MonitorType.GROUP`
- Any other string -> `MonitorType.HTTP`

There is no `port` key in `common_kwargs`, despite `port` being a recognized
monitor type. Do not document or add support for extra monitor fields without
tracing them through the helper.

## Upsert, removal, and force behavior

Normal item flow:

1. Validate `name`.
2. Find the first exact-name existing monitor.
3. If removal state is requested, delete it if present and return.
4. Convert type and build non-None keyword arguments.
5. If `force` is truthy and an existing monitor is present, delete its ID and
   clear the existing record.
6. Edit the existing monitor by ID, or add a new monitor.

Removal state is active when `state` lowercased and stripped is one of
`remove`, `absent`, or `deleted`, or when `remove` is truthy. Missing same-name
monitors make removal a no-op. Missing IDs raise `UptimeKumaException`.

Force recreation is destructive: it deletes the matching monitor and creates a
new one. The Ansible command does not define `changed_when`, so successful
helper execution is normally reported as changed even when an edit is
semantically identical.

The helper catches `UptimeKumaException`, prints an error, and exits with code
1. JSON file read errors exit with code 2. Other uncaught exceptions are not
normalized by the helper.

## Authentication and TLS

The helper creates `UptimeKumaApi(args.url, ssl_verify=not args.no_verify,
timeout=timeout)` and requires both username and password before calling
`api.login`. The default is certificate verification enabled. When
`uptimekuma_validate_certs` is false, the task adds `--no-verify`.

The final Ansible command has:

```yaml
no_log: "{{ not (wit_devmode | default(false)) }}"
```

Keep `wit_devmode` false for normal credential-bearing runs. Do not add
credentials to command arguments, debug output, examples, or documentation.

## Execution context and external integration

The API client, virtualenv, payload, helper, and command all run on
`localhost`. The optional DNS check follows `wit.dnstools`'s own behavior and
may require `hostip` and DNS tooling on the target/controller context defined by
that role.

The role has no tags. It has no functional handlers. It does not expose an
Ansible tag for selecting monitor management. Use the role variables or include
the task file explicitly only after inspecting the desired execution context.

## Molecule and repository usage

The Molecule scenario uses Docker with
`geerlingguy/docker-ubuntu2204-ansible:latest`, root over the Docker connection,
and a temporary filesystem setup. It installs collections from
`molecule/default/collections/requirements.yml` and runs `yamllint .` and
`ansible-lint .` as its lint configuration.

The current converge file defaults to `role_name: wit.ansible-tpl`, not
`wit.uptimekuma`, and sets `common_skip_dns_check: true`. The verify file only
performs a debug and a true assertion. These fixtures do not validate a live
Uptime Kuma integration.

Parent repository usage defines `uptimekuma_url` globally and supplies
`uptimekuma_monitors` from host variables. Inspect those files before changing
assumptions about how monitor lists are selected.

## Safe modification workflow

1. Read `tasks/main.yml`, `tasks/manage-monitors.yml`, and
   `files/manage_monitors.py` together before modifying the API path.
2. Trace every monitor field from YAML input through `common_kwargs` to the
   `uptime-kuma-api` method.
3. Preserve `delegate_to: localhost`, `run_once`, `no_log`, and temporary-file
   permissions unless the user explicitly requests a behavior change.
4. Do not claim Uptime Kuma HTTP API-key support; the current implementation
   uses username/password Socket.IO login.
5. If adding a monitor type, update type conversion and verify all required
   fields are forwarded by the helper.
6. If changing matching behavior, review duplicate names, ID selection, force
   deletion, and removal no-op semantics.
7. If adding a field with a meaningful `null` value, change the None-filtering
   behavior intentionally and document its effect.
8. Keep credentials in Vault and do not leave them in `/tmp`, logs, or examples
   beyond the existing runtime behavior.
9. Do not modify `README.de.md` based on assumptions; inspect it separately if
   synchronized documentation is requested.
10. Do not run an Ansible playbook or Molecule during documentation-only work.

## Known discrepancies

- The old README described an HTTP `/api/monitor` API-key flow; source code uses
  `uptime-kuma-api` Socket.IO and username/password authentication.
- The old README claimed `parent: null` removes group assignment, but the helper
  removes None values before editing.
- The helper recognizes `port` but does not forward a port value.
- `defaults/main.yml` defines no variables; all connection and monitor values
  are external or task-level fallbacks.
- `run_once` means only one host applies monitor management in a multi-host
  play.
- Temporary payload and helper files are not cleaned up.
- Molecule's converge role name and verification do not target the current role.
- No role-local automated test performs a real API operation.

When source behavior changes, update this file and `README.md` from the source.
Do not use this document instead of reading the implementation.

## Safe verification

Use checks that do not execute an Ansible playbook:

```text
yamllint .
ansible-lint .
```

For documentation-only changes, parse fenced YAML examples, check Markdown
structure, inspect the role-submodule diff, and report pre-existing lint errors
separately from current documentation changes.
