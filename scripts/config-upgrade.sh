#!/usr/bin/env bash
#
# config-upgrade.sh - Upgrade config.yaml to match config.example.yaml
#
# 1. Runs version-specific migrations (value replacements, renames, etc.)
# 2. Merges missing fields from the example into the user config
# 3. Backs up config.yaml to config.yaml.bak before modifying.

set -e

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
EXAMPLE="$REPO_ROOT/config.example.yaml"

if command -v cygpath >/dev/null 2>&1; then
    REPO_ROOT_WIN="$(cygpath -w "$REPO_ROOT")"
else
    REPO_ROOT_WIN="$REPO_ROOT"
fi

# Upgrade the config.yaml the Gateway loads. Ask the harness resolver rather
# than copying its order: with both <checkout>/config.yaml and
# backend/config.yaml present, `make dev` reads the checkout copy. The import
# loads .env as the Gateway does; VASSILFLOW_PROJECT_ROOT then defaults to the
# checkout, as in serve.sh. Prints nothing when no config exists yet.
# Pass the payload on stdin instead of `python -c`: on Windows setups where
# python/uv resolve through pyenv-win shim layers, arguments cross a cmd.exe
# reparse boundary that mangles multi-line argv (observed as a bogus
# "IndentationError: unexpected indent" on '|| goto :error'). stdin is safe.
CONFIG="$(cd "$REPO_ROOT/backend" && REPO_ROOT_WIN_PATH="$REPO_ROOT_WIN" uv run --no-sync python - <<'VASSILFLOW_UPGRADE_PY'
import os
import sys

try:
    from vassilflow.env import load_selected_env_file

    # Honor an explicit VASSILFLOW_ENV_FILE selection first: values loaded here
    # keep precedence over anything app_config's import-time load discovers,
    # matching the Gateway. Only with no selector do we load the checkout .env
    # explicitly, so the probe does not depend on dotenv's frame-based discovery
    # anchoring inside the harness package. Bonus: loading before the import
    # below lets VASSILFLOW_PROJECT_ROOT in the checkout .env win over the
    # setdefault, as it does for the Gateway.
    if not load_selected_env_file():
        from dotenv import load_dotenv

        load_dotenv(os.path.join(os.environ['REPO_ROOT_WIN_PATH'], '.env'))

    from vassilflow.config.app_config import AppConfig
    import yaml  # noqa: F401
except ModuleNotFoundError as exc:
    sys.exit(
        f"ERROR: Backend Python environment is missing '{exc.name}'. "
        "Sync host dependencies first with: cd backend && uv sync --locked"
    )

os.environ.setdefault('VASSILFLOW_PROJECT_ROOT', os.environ['REPO_ROOT_WIN_PATH'])
try:
    sys.stdout.write(str(AppConfig.resolve_config_path()))
except FileNotFoundError as exc:
    # An explicit VASSILFLOW_CONFIG_PATH that does not exist stops the Gateway
    # too; never upgrade a fallback file in its place.
    if os.environ.get('VASSILFLOW_CONFIG_PATH'):
        sys.exit(f'ERROR {exc}')
except ValueError as exc:
    sys.exit(f'ERROR {exc}')
VASSILFLOW_UPGRADE_PY
)"

if [ ! -f "$EXAMPLE" ]; then
    echo "✗ config.example.yaml not found at $EXAMPLE"
    exit 1
fi

if [ -z "$CONFIG" ]; then
    echo "No config.yaml found — creating from example..."
    cp "$EXAMPLE" "$REPO_ROOT/config.yaml"
    echo "OK config.yaml created. Please review and set your API keys."
    exit 0
fi

# Use inline Python to do migrations + recursive merge with PyYAML
if command -v cygpath >/dev/null 2>&1; then
    CONFIG_WIN="$(cygpath -w "$CONFIG")"
    EXAMPLE_WIN="$(cygpath -w "$EXAMPLE")"
else
    CONFIG_WIN="$CONFIG"
    EXAMPLE_WIN="$EXAMPLE"
fi

cd "$REPO_ROOT/backend" && CONFIG_WIN_PATH="$CONFIG_WIN" EXAMPLE_WIN_PATH="$EXAMPLE_WIN" uv run --no-sync python - <<'VASSILFLOW_UPGRADE_PY'
import os
import sys, shutil, copy, re, secrets
from pathlib import Path

try:
    import yaml
except ModuleNotFoundError as exc:
    sys.exit(
        f"ERROR: Backend Python environment is missing '{exc.name}'. "
        "Sync host dependencies first with: cd backend && uv sync --locked"
    )

config_path = Path(os.environ['CONFIG_WIN_PATH'])
example_path = Path(os.environ['EXAMPLE_WIN_PATH'])

with open(config_path, encoding='utf-8') as f:
    raw_text = f.read()
    user = yaml.safe_load(raw_text) or {}

with open(example_path, encoding='utf-8') as f:
    example = yaml.safe_load(f) or {}

def parse_config_version(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


user_version = parse_config_version(user.get('config_version', 0))
example_version = parse_config_version(example.get('config_version', 0))

if user_version >= example_version:
    print(f'OK config.yaml is already up to date (version {user_version}).')
    sys.exit(0)

print(f'Upgrading config.yaml: version {user_version} -> {example_version}')
print()

# ── Migrations ───────────────────────────────────────────────────────────
# Each migration targets a specific version upgrade.
# 'replacements': list of (old_string, new_string) applied to the raw YAML text.
#   This handles value changes that a dict merge cannot catch.
# 'data_transform': callable applied to the parsed config after text migrations.

RAGFLOW_PROVIDER_KEYS = (
    'base_url',
    'api_key',
    'timeout',
    'page_size',
    'similarity_threshold',
    'vector_similarity_weight',
    'top_k',
    'max_chars_per_chunk',
    'max_total_chars',
)


def migrate_knowledge_provider_settings(data):
    # Move legacy RAGFlow settings to the provider tool and remove them from the generic block.
    knowledge_base = data.get('knowledge_base')
    tools = data.get('tools')
    target = None
    has_configured_knowledge_tool = False
    if isinstance(tools, list):
        has_configured_knowledge_tool = any(
            isinstance(tool, dict) and tool.get('group') == 'knowledge'
            for tool in tools
        )
        target = next(
            (
                tool
                for tool in tools
                if isinstance(tool, dict)
                and tool.get('name') == 'knowledge_search'
                and tool.get('use') == 'vassilflow.community.ragflow.tools:knowledge_search_tool'
            ),
            None,
        )

    changes = []
    # Before the capability gate shipped, a tools-only knowledge configuration
    # was valid and enabled by the presence of the provider tool itself. Preserve
    # that provider-neutral behavior when the merge adds the example's
    # ``enabled: false`` gate. Explicit operator values still win.
    if not isinstance(knowledge_base, dict):
        if not has_configured_knowledge_tool:
            return changes
        knowledge_base = data['knowledge_base'] = {'enabled': True}
        changes.append('knowledge_base.enabled set to true (preserved configured knowledge tools)')

    if 'enabled' not in knowledge_base and has_configured_knowledge_tool:
        knowledge_base['enabled'] = True
        changes.append('knowledge_base.enabled set to true (preserved configured knowledge tools)')

    for key in RAGFLOW_PROVIDER_KEYS:
        if key not in knowledge_base:
            continue
        if target is None:
            changes.append(f'knowledge_base.{key} removed (no RAGFlow knowledge_search tool configured)')
        elif key in target:
            changes.append(f'knowledge_base.{key} removed (tools.knowledge_search.{key} preserved)')
        else:
            target[key] = knowledge_base[key]
            changes.append(f'knowledge_base.{key} -> tools.knowledge_search.{key}')
        del knowledge_base[key]
    return changes


MIGRATIONS = {
    1: {
        'description': 'Rename src.* module paths to vassilflow.*',
        'replacements': [
            ('src.community.', 'vassilflow.community.'),
            ('src.sandbox.', 'vassilflow.sandbox.'),
            ('src.models.', 'vassilflow.models.'),
            ('src.tools.', 'vassilflow.tools.'),
        ],
    },
    21: {
        'description': 'Remove retired built-in document tools from existing configurations',
        'list_removals': [
            (
                'tools',
                'use',
                ('vassilflow.community.office.', 'src.community.office.'),
            ),
        ],
    },
    46: {
        'description': 'Preserve configured knowledge providers and move RAGFlow settings to the knowledge_search tool',
        'data_transform': migrate_knowledge_provider_settings,
    },
}


def migrate_pii_token_secret(data):
    # token_secret became mandatory whenever pii_redaction is enabled (v47).
    # A v46 deployment that enabled redaction without a secret would fail
    # startup after the upgrade, so generate a random deployment-scoped
    # secret and persist it here; the .bak backup taken below covers the
    # original file.
    pii = data.get('pii_redaction')
    changes = []
    if not isinstance(pii, dict) or not pii.get('enabled'):
        return changes
    secret = pii.get('token_secret')
    if isinstance(secret, str) and secret.strip():
        return changes
    pii['token_secret'] = secrets.token_urlsafe(32)
    changes.append('pii_redaction.token_secret generated (required for enabled redaction; a random value was persisted to config.yaml)')
    return changes


MIGRATIONS[47] = {
    'description': 'Generate a token_secret for deployments with pii_redaction enabled (now mandatory)',
    'data_transform': migrate_pii_token_secret,
}

# Apply migrations in order for versions (user_version, example_version]
migrated = []
value_replacements = []
list_additions = []
list_removals = []
for version in range(user_version + 1, example_version + 1):
    migration = MIGRATIONS.get(version)
    if not migration:
        continue
    desc = migration.get('description', f'Migration to v{version}')
    for old, new in migration.get('replacements', []):
        if old in raw_text:
            raw_text = raw_text.replace(old, new)
            migrated.append(f'{old} -> {new}')
    value_replacements.extend(migration.get('value_replacements', []))
    list_additions.extend(migration.get('list_additions', []))
    list_removals.extend(migration.get('list_removals', []))

# Re-parse after text migrations
user = yaml.safe_load(raw_text) or {}

for list_key, value_key, prefixes in list_removals:
    values = user.get(list_key)
    if not isinstance(values, list):
        continue
    kept = []
    for item in values:
        value = item.get(value_key) if isinstance(item, dict) else None
        if isinstance(value, str) and value.startswith(prefixes):
            identity = item.get('name', value)
            migrated.append(f'{list_key}: removed retired tool {identity}')
        else:
            kept.append(item)
    user[list_key] = kept

for list_key, identity_key, item, required_names in list_additions:
    values = user.get(list_key)
    if not isinstance(values, list):
        # Let the recursive merge add the complete example list when the key is absent.
        continue
    existing_names = {
        value.get(identity_key)
        for value in values
        if isinstance(value, dict) and isinstance(value.get(identity_key), str)
    }
    identity = item.get(identity_key)
    if identity in existing_names or not existing_names.intersection(required_names):
        continue
    values.append(copy.deepcopy(item))
    migrated.append(f'{list_key}: added {identity}')

if value_replacements:
    def replace_values(node, path=''):
        if isinstance(node, dict):
            for key, value in list(node.items()):
                key_path = f'{path}.{key}' if path else str(key)
                node[key] = replace_values(value, key_path)
        elif isinstance(node, list):
            for index, value in enumerate(list(node)):
                node[index] = replace_values(value, f'{path}[{index}]')
        elif isinstance(node, str):
            for old, new in value_replacements:
                if node == old:
                    migrated.append(f'{path}: {old} -> {new}')
                    return new
        return node

    user = replace_values(user)

# Apply structured migrations to the parsed config.
for version in range(user_version + 1, example_version + 1):
    migration = MIGRATIONS.get(version)
    transform = migration.get('data_transform') if migration else None
    if transform:
        migrated.extend(transform(user))

if migrated:
    print(f'Applied {len(migrated)} migration(s):')
    for m in migrated:
        print(f'  ~ {m}')
    print()

# ── Merge missing fields ─────────────────────────────────────────────────

added = []

def merge(target, source, path=''):
    """Recursively merge source into target, adding missing keys only."""
    for key, value in source.items():
        key_path = f'{path}.{key}' if path else key
        if key not in target:
            target[key] = copy.deepcopy(value)
            added.append(key_path)
        elif isinstance(value, dict) and isinstance(target[key], dict):
            merge(target[key], value, key_path)

merge(user, example)

# Always update config_version
user['config_version'] = example_version

# ── Write ─────────────────────────────────────────────────────────────────

backup = config_path.with_suffix('.yaml.bak')
shutil.copy2(config_path, backup)
print(f'Backed up to {backup.name}')

with open(config_path, 'w', encoding='utf-8') as f:
    yaml.dump(user, f, default_flow_style=False, allow_unicode=True, sort_keys=False)

if added:
    print(f'Added {len(added)} new field(s):')
    for a in added:
        print(f'  + {a}')

if not migrated and not added:
    print('No changes needed (version bumped only).')

print()
print(f'OK config.yaml upgraded to version {example_version}.')
print('  Please review the changes and set any new required values.')
VASSILFLOW_UPGRADE_PY
