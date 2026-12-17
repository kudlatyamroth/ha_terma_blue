# Terma KTX 4 Blue — project recipes. Python target comes from pyproject.toml.

# Local settings (HA_SSH, HA_SSH_PORT, HA_CONFIG_DIR) live in .env, which git ignores. See .env.example.
set dotenv-load

integration := "terma_blue"

default:
    @just --list

# Install / update the dev environment (.venv).
sync:
    uv sync

# Ruff lint + format, then ruff and ty checks (`just py-check check` = report only).
py-check MODE="fix":
    #!/usr/bin/env bash
    set -euo pipefail
    if [[ "{{MODE}}" == "fix" ]]; then
        uv run --quiet ruff check --fix .
        uv run --quiet ruff format .
    elif [[ "{{MODE}}" != "check" ]]; then
        echo "MODE must be 'fix' or 'check', got '{{MODE}}'" >&2
        exit 1
    fi
    uv run --quiet ruff check .
    uv run --quiet ruff format --check .
    uv run --quiet ty check

# Run the test suite.
test *ARGS:
    uv run --quiet pytest {{ARGS}}

# Copy the integration to Home Assistant over SSH and restart HA core (`just deploy norestart` skips the restart).
deploy RESTART="restart":
    #!/usr/bin/env bash
    set -euo pipefail
    : "${HA_SSH:?set HA_SSH=user@host in .env (see .env.example)}"
    ssh_opts=(${HA_SSH_PORT:+-p "$HA_SSH_PORT"})
    cfg="${HA_CONFIG_DIR:-/config}"
    dir="$cfg/custom_components"
    echo "Deploying {{integration}} to $HA_SSH:$dir"
    tar -C custom_components --exclude=__pycache__ -cf - {{integration}} \
      | ssh "${ssh_opts[@]}" "$HA_SSH" "set -e; sudo -n mkdir -p '$dir'; sudo -n rm -rf '$dir/{{integration}}'; \
          sudo -n tar -C '$dir' -o -xf -; grep '\"version\"' '$dir/{{integration}}/manifest.json'"
    if [[ "{{RESTART}}" == "restart" ]]; then
        echo "Restarting Home Assistant core..."
        # A login shell sources /etc/profile.d/homeassistant.sh, which sets SUPERVISOR_TOKEN.
        ssh "${ssh_opts[@]}" "$HA_SSH" "bash -lc 'ha core restart'"
    else
        echo "Skipped restart."
    fi

# Commitizen (`just cz check` = Conventional Commits on this branch since origin/main; other args go to cz).
cz *ARGS="check":
    #!/usr/bin/env bash
    set -euo pipefail
    if [[ "{{ARGS}}" == "check" ]]; then
        uv run --quiet cz check --rev-range origin/main..HEAD
    else
        uv run --quiet cz {{ARGS}}
    fi
