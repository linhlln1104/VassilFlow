# VassilFlow extensions

Use the [reference extension](vassilflow-extension-example/README.md) for backend
contributions and the [conversation bookmarks example](vassilflow-extension-bookmarks/README.md)
for full-stack contributions. Both use the public `vassilflow-extension-api` contract.

To contribute a new extension, start with an [Extension proposal](https://github.com/linhlln1104/VassilFlow/issues/new?template=extension-proposal.yml).
After discussion, develop the package in an independent repository. See the
[contribution process](../CONTRIBUTING.md#propose-a-new-extension) for hosting and
community support.

## Published extensions

These extensions ship with this repository and match its extension contract. They
are not on a package index: install them from the checkout, never by name.

| Extension | Package | What it does |
| --- | --- | --- |
| [agent-teams](vassilflow-extension-agent-teams/README.md) | `vassilflow-extension-agent-teams` | Coordinate independent Custom Agents in teams. |
| [jev-classify](vassilflow-extension-jev-classify/README.md) | `vassilflow-extension-jev-classify` | Classify text lists for agent workflows. |
| [jev-context](vassilflow-extension-jev-context/README.md) | `vassilflow-extension-jev-context` | Prune old read-only tool results. |
| [jev-screening](vassilflow-extension-jev-screening/README.md) | `vassilflow-extension-jev-screening` | Flag potentially unsafe instructions in fetched content. |
| [knowledge](vassilflow-extension-knowledge/README.md) | `vassilflow-extension-knowledge` | Try a synthetic read-only knowledge provider. |
| [knowledge-center](vassilflow-extension-knowledge-center/README.md) | `vassilflow-extension-knowledge-center` | Browse authorized knowledge spaces and submit documents. |
| [knowledge-management](vassilflow-extension-knowledge-management/README.md) | `vassilflow-extension-knowledge-management` | Ingest and manage knowledge documents. |
| [knowledge-platform](vassilflow-extension-knowledge-platform/README.md) | `vassilflow-extension-knowledge-platform` | Manage knowledge connections, spaces, policies and sharing. |
| [lightrag](vassilflow-extension-lightrag/README.md) | `vassilflow-extension-lightrag` | Retrieve LightRAG documents and entity relations. |
| [office-preview](vassilflow-extension-office-preview/README.md) | `vassilflow-extension-office-preview` | Preview Word, Excel and PowerPoint artifacts. |
| [report-sections](vassilflow-extension-report-sections/README.md) | `vassilflow-extension-report-sections` | Write and assemble long reports by section. |
| [retrieval](vassilflow-extension-retrieval/README.md) | `vassilflow-extension-retrieval` | Try offline scoped retrieval and tool artifacts. |
| [run-postmortem](vassilflow-extension-run-postmortem/README.md) | `vassilflow-extension-run-postmortem` | Generate reports from completed-run evidence. |
| [skill-evolution](vassilflow-extension-skill-evolution/README.md) | `vassilflow-extension-skill-evolution` | Evaluate and apply evidence-gated skill changes. |
| [weknora](vassilflow-extension-weknora/README.md) | `vassilflow-extension-weknora` | Retrieve from WeKnora with dataset and document scoping. |
| [workflows](vassilflow-extension-workflows/README.md) | `vassilflow-extension-workflows` | Orchestrate AgentRuns with JavaScript workflows. |
| [workspace-search](vassilflow-extension-workspace-search/README.md) | `vassilflow-extension-workspace-search` | Search visible conversation message text. |

## Install a published extension

From the root of your VassilFlow checkout, point the extension manager at the
package directory. For example:

```bash
make extension-install SOURCE="$PWD/examples/vassilflow-extension-report-sections"
make extension-list
```

Follow the package README's configuration instructions and restart Gateway.
Rebuild the Gateway image with `make up` when using the production Docker setup.
Run `make extension-upgrade` with the same path after updating the checkout. See [extension manager commands](../docs/guide/knowledge-retrieval.md)
for Git and local development sources.

## Describe the extension

Package `vassilflow-extension.json` beside the entrypoint's Python module (beside
`__init__.py` for a package). Capability Center renders this public description
without requiring a browser module. Use the full-stack plugin namespace as `id`,
or a unique stable ID for a backend-only extension. A v1 document requires an ID,
at least one locale, and a nonempty **title**, **description** (purpose) and
**usage** list in every supplied locale. `category`, `icon`, `requirements` and
`docs_url` are optional; omit requirements when none apply. Supported `category`
values are `orchestration`, `knowledge`, `workspace`, `governance`, and `examples`
(omitted or unrecognized categories fall back to "Other" in Capability Center),
and `icon` selects a curated icon name from `vassilflow.extensions.documentation.ICONS`.
Keep secrets and deployment configuration out
of this file. Names, purposes and instructions are authored by the package;
loaded/enabled state and registered tools come from the host.

```json
{
  "schema_version": 1,
  "id": "company.helper",
  "category": "governance",
  "icon": "wrench",
  "locales": {
    "en-US": {
      "title": "Task statistics",
      "description": "Collect tool-call statistics during tasks.",
      "usage": [
        {"title": "Run a task", "description": "Statistics are collected automatically after activation."}
      ]
    }
  }
}
```

The packaging checker validates this file when present and detects omitted wheel
resources. Older packages without it remain compatible. Invalid optional copy
produces a startup diagnostic while the working extension remains available.
Gateway reads copy at startup only, after successful registration. Disabled and
failed packages are not imported for documentation; a catalog entry alone does
not prove activation. A documented backend extension with actual registrations
appears in discovery even if it supplies no full-stack plugin.

For bundled examples, update their package files and run
`python scripts/sync_extension_documentation.py` from the repository root. The
generated frontend snapshot supplies descriptions before installation; installed
package copy takes precedence. Backend tests check that the snapshot is current.

## Edit, test, check, then install

1. Copy the selected example outside the VassilFlow checkout. Rename its Python
   package, distribution and `vassilflow.extensions` entry point. For a full-stack
   plugin, also choose its own namespace and browser module name.
2. Follow the example's README to configure its dependencies and run its tests.
   Keep package behavior tests alongside the extension. For a bundled example
   with a `tests/` directory, CI installs the package with its `dev` extra next
   to this checkout's `vassilflow-extension-api`, then runs `pytest`, `ruff check`
   and `ruff format --check`.
3. From the VassilFlow checkout root, prepare the backend environment with
   `make -C backend install`, then check the package:

   ```bash
   uv run --project backend --no-sync python scripts/check_extension.py /absolute/path/to/your-extension
   ```

   To try the checker on an unchanged example:

   ```bash
   uv run --project backend --no-sync python scripts/check_extension.py examples/vassilflow-extension-bookmarks
   ```

4. Follow that example's deployment and try-it instructions. Restart Gateway,
   refresh the browser when applicable, and exercise the installed feature.
   Use `make extension-upgrade SOURCE=/absolute/path/to/your-extension` to apply
   later source edits: local installs are snapshots.

## What the checker covers

The script builds a wheel in a temporary directory, checks exactly one extension
entry point and its packaged Python module, parses packaged Python syntax, and
checks that the API dependency range accepts this checkout's contract version.
It validates conventional `ui_manifest.json` resources with the same validator
used by Gateway, including detecting manifests left out of the wheel in flat or
`src/` layouts. A custom manifest filename needs an explicit wheel-relative path:

```bash
uv run --project backend --no-sync python scripts/check_extension.py /absolute/path/to/your-extension --manifest your_package/resources.json
```

The build executes the package's build backend, so check trusted sources. The
checker does not import the extension, call `install()`, install the extension, or
change deployment configuration. Registration/configuration behavior and the
`@extension` version marker are verified when loading the plugin; continue to run
the package tests and the installed feature after packaging checks pass.
