# wit.ansible-tpl

Minimal Ansible template for building reusable roles and playbooks with Molecule testing and Galaxy-ready metadata.
You can find roles created with this template at my GitHub page [Wisniewski IT Solutions](https://github.com/ManfredWisniewski?tab=repositories)

## Features
- **Role-first layout** under `roles/` with Galaxy metadata.
- **Molecule** scenario `default/` for lint, converge, verify, idempotence.
- **Collections/roles management** via Galaxy requirements.
- **Make targets** (optional) for common tasks.
- **GitHub Actions-ready** for running Molecule tests in CI.

## Requirements
- Ansible >= 2.15
- Python >= 3.10
- Molecule + Docker (for local tests)

## Project structure
- `roles/<your_role>/` — role code.
- `roles/<your_role>/meta/main.yml` — Galaxy info.
- `roles/<your_role>/molecule/default/` — Molecule scenario.

## Quickstart
- Clone this repository using the template functionality and give it your name `your_role/`.
- Declare dependencies in:
  - `your_role/meta/main.yml` (role deps, if truly required)
- Install deps:
  ```bash
  ansible-galaxy install -r requirements.yml
  ```
- Add some logic to `your_role/tasks/main.yml`.
## Variables
- Put shared defaults in `your_role/defaults/main.yml`.
- Keep variables modular and prefixed, e.g. `your_role_*`.

## Testing (Molecule)
- Scenario at `your_role/molecule/default/`.
- Collections/roles resolved via Molecule `dependency` step.
- Typical flow:
  ```bash
  molecule test
  # or
  molecule converge
  molecule verify
  ```
## Linting
- `ansible-lint` and `yamllint` can be invoked from the scenario’s `lint` section or manually:
  ```bash
  yamllint .
  ansible-lint .
  ```

## CI
- Run:
  - `ansible-galaxy install -r requirements.yml`
  - `molecule test` inside `your_role/`

## GitHub Actions
- You can add a minimal workflow like:
  ```yaml
  name: Molecule
  on:
    push:
    pull_request:
  jobs:
    test:
      runs-on: ubuntu-latest
      steps:
        - uses: actions/checkout@v4
        - uses: actions/setup-python@v5
          with:
            python-version: '3.x'
        - name: Install dependencies
          run: |
            python -m pip install --upgrade pip
            pip install ansible molecule-plugins[docker] docker ansible-lint yamllint
            ansible-galaxy install -r roles/requirements.yml
        - name: Run Molecule
          working-directory: roles/your_role
          run: |
            molecule test
  ```

## Conventions
- Keep tasks small and idempotent.
- Use `include_role`/`import_tasks` for modularity.
- Tag critical operations, support `--skip-tags`.
- Avoid role hard-dependencies unless absolutely necessary; prefer documenting variables and expectations.

## License
MIT

## Author
Manfred Wisniewski - WIT Solutions


# wit.uptimekuma

Manage Uptime Kuma monitors via Ansible using the HTTP API and an API key.

## Requirements

- Set variables (e.g. group_vars):
  - `uptimekuma_url`: Base URL, e.g. `https://uptimekuma.example.com`
  - `uptimekuma_api_key`: API key with permission to manage monitors
  - `uptimekuma_monitors`: List of monitor JSON bodies to POST to the API

## Tasks

- The role posts each item from `uptimekuma_monitors` to `{{ uptimekuma_url }}/api/monitor`.
- Headers: `Authorization: Bearer <API_KEY>`.

## Examples

Define in `group_vars/…/vars.yml` or `host_vars/…/vars.yml`:

```yaml
uptimekuma_url: "https://uptimekuma.example.com"
uptimekuma_api_key: "<vaulted>"

# Each item is sent as JSON to /api/monitor
uptimekuma_monitors:
  # Group (logical grouping via a dedicated monitor of type 'group' if supported by your instance)
  - {
      name: "Production",
      type: "group"
    }

  # HTTP(S) monitor
  - {
      name: "Homepage",
      type: "http",
      url: "https://www.example.com/",
      interval: 60,
      maxretries: 3,
      retryInterval: 20,
      upsideDown: false
    }

  # HTTP(S) monitor with upside down mode (expect failure as up)
  - {
      name: "Maintenance Page",
      type: "http",
      url: "https://maintenance.example.com/",
      interval: 60,
      upsideDown: true
    }

  # HTTP(S) - keyword
  - {
      name: "Docs keyword",
      type: "keyword",
      url: "https://docs.example.com/",
      keyword: "Getting Started",
      interval: 120
    }

  # DNS
  - {
      name: "DNS A www.example.com",
      type: "dns",
      hostname: "www.example.com",
      dns_resolve_server: "8.8.8.8",
      dns_resolve_type: "A",
      interval: 60
    }

  # Docker (container health)
  - {
      name: "webapp container",
      type: "docker",
      docker_container: "webapp",
      docker_host: "unix:///var/run/docker.sock",
      interval: 60
    }

  # Activate notifications (attach one or more existing notification channels by ID)
  - {
      name: "API backend",
      type: "http",
      url: "https://api.example.com/health",
      interval: 60,
      notificationIDList: [ 1, 2 ]
    }
```

Notes:
- Ensure the monitor body fields match your Uptime Kuma version and configuration.
- Existing notification channels must be created in Uptime Kuma UI/API; reference their IDs in `notificationIDList`.

### Finding notification IDs

- In the Uptime Kuma UI, go to Settings → Import/Export → Export Backup.
- Download and open the JSON file.
- Locate the notifications section and use the numeric `id` values for `notificationIDList`.

## Removal and update (forced recreate)

- `remove` or `state: remove|absent|deleted` removes an existing monitor (matched by `name`).
- `force: true` deletes an existing monitor with the same `name` before creating a fresh one.

Examples:

```yaml
# Remove by name
uptimekuma_monitors:
  - { name: "legacy-service", state: "remove" }

# Force re-create with clean configuration
uptimekuma_monitors:
  - {
      name: "usc-jiu-jitsu.de",
      type: "keyword",
      url: "https://usc-jiu-jitsu.de/",
      keyword: "Kontakt",
      interval: 480,
      maxretries: 3,
      retryInterval: 60,
      force: true
    }
```

## Group assignment

- Use `parent` to set the numeric group ID a monitor belongs to.
- Use `parent: null` to remove a monitor from any group.

Examples:

```yaml
# Assign to group ID 5
uptimekuma_monitors:
  - {
      name: "Homepage",
      type: "http",
      url: "https://www.example.com/",
      interval: 60,
      parent: 5
    }

# Remove from any group (optionally with force to clean old state)
uptimekuma_monitors:
  - {
      name: "Homepage",
      type: "http",
      url: "https://www.example.com/",
      interval: 60,
      parent: null,
      force: true
    }
```

## Documentation
[Uptime Kuma API Documentation](https://github.com/louislam/uptime-kuma/wiki/API-Documentation)