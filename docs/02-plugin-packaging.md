# Plugin packaging and installation

## 1. Compatibility promise

There is no single native plugin format shared by every agent. This repository will use a portable core plus thin host adapters.

| Host | Discovery | Main integration |
|---|---|---|
| Hermes Agent | Agent Plugins v1 | `plugin.json`, `mcp.json`, `skills/` |
| Claude Code | Claude Code plugin marketplace | `.claude-plugin/plugin.json`, `.mcp.json`, shared `skills/` |
| Generic MCP client | MCP stdio | `mcp.json` |
| Generic Agent Skills client | `skills/` | Copy or install the skills tree |
| No plugin support | Standalone CLI | `uvx` or `pipx` installation |

The portable package is the source of truth. Host-specific files are adapters, not forks.

## 2. Root package

The repository root is the plugin root.

Required files:

```text
plugin.json
mcp.json
skills/
```

### plugin.json

```json
{
  "$schema": "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json",
  "name": "sft-video-flow",
  "version": "0.1.0",
  "description": "Local-first SFT video search, queue, duplicate check, and artifact review workflow.",
  "author": {
    "name": "Andrey",
    "url": "https://github.com/Staxan"
  },
  "repository": "https://github.com/Staxan/sft-video-flow",
  "homepage": "https://github.com/Staxan/sft-video-flow#readme",
  "keywords": [
    "sft",
    "video-review",
    "mcp",
    "youtube",
    "quality-control"
  ],
  "license": "MIT"
}
```

The project uses the MIT license. The repository is public. Secrets must never be committed; configuration belongs in environment variables or a local untracked `.env` file.

### mcp.json

The MCP server is started from a bundled launcher.

```json
{
  "$schema": "https://agent-plugins.org/schemas/1.0.0/mcp.schema.json",
  "mcpServers": {
    "sft-video-flow": {
      "type": "stdio",
      "command": "./bin/sft-video-flow-mcp",
      "args": [],
      "env": {
        "SFT_VIDEO_FLOW_HOME": "${PLUGIN_DATA}"
      },
      "cwd": "${PLUGIN_ROOT}"
    }
  }
}
```

Windows launcher is a separate release task. The Python entrypoint remains identical.

## 3. Hermes installation

Planned commands:

```bash
hermes plugins install Staxan/sft-video-flow
hermes plugins enable sft-video-flow
```

Hermes will expose the portable skills with the plugin namespace and start the MCP server from `mcp.json`.

Verification:

```bash
hermes plugins list
hermes plugins doctor sft-video-flow
```

Acceptance:

- the plugin appears as enabled;
- skills appear in `skills_list`;
- MCP tools appear in the tool registry;
- the web command starts the local UI.

## 4. Claude Code installation

Files:

```text
.claude-plugin/
├── plugin.json
└── marketplace.json
.mcp.json
skills/
```

### .claude-plugin/plugin.json

```json
{
  "name": "sft-video-flow",
  "displayName": "SFT Video Flow",
  "version": "0.1.0",
  "description": "Search, triage, duplicate-check, and review SFT video candidates.",
  "author": {
    "name": "Andrey",
    "url": "https://github.com/Staxan"
  },
  "repository": "https://github.com/Staxan/sft-video-flow",
  "license": "MIT",
  "keywords": ["sft", "video", "review", "mcp"]
}
```

### .claude-plugin/marketplace.json

```json
{
  "name": "sft-video-flow",
  "description": "SFT video review tooling",
  "owner": {
    "name": "Andrey"
  },
  "plugins": [
    {
      "name": "sft-video-flow",
      "source": "./",
      "description": "Search, triage, duplicate-check, and review SFT video candidates."
    }
  ]
}
```

### Install

```text
/plugin marketplace add Staxan/sft-video-flow
/plugin install sft-video-flow@sft-video-flow
```

Validation:

```bash
claude plugin validate .
```

## 5. Generic MCP client

Use `mcp.json` directly, or register the stdio command:

```text
command: ./bin/sft-video-flow-mcp
cwd: /path/to/sft-video-flow
```

Data is stored under the path supplied in `SFT_VIDEO_FLOW_HOME`.

## 6. Standalone installation

Recommended:

```bash
uv tool install git+https://github.com/Staxan/sft-video-flow
sft-video-flow serve
```

Development:

```bash
git clone https://github.com/Staxan/sft-video-flow
cd sft-video-flow
uv sync --extra analysis
uv run sft-video-flow serve
```

Docker is a later optional distribution channel.

## 7. Skills bundle

The plugin will ship all existing project skills and references:

```text
skills/
├── sft-video-review/
│   ├── SKILL.md
│   └── references/
│       ├── exam_primary_instruction.txt
│       ├── reviewed_instruction.txt
│       ├── fast_video_search.md
│       └── project_corner_cases.md
└── video-block-qa/
    └── SKILL.md
```

Rules:

- the primary exam instruction has highest priority;
- duplicate rules must be removed during consolidation;
- skill text must not contain secrets;
- project-specific documents must be reviewed before making the repository public;
- the skills must describe the manual final decision and the staged handoff.

## 8. Executable launchers

The plugin needs deterministic entrypoints that do not depend on a configured shell.

Planned files:

```text
bin/sft-video-flow
bin/sft-video-flow-mcp
bin/sft-video-flow.cmd
bin/sft-video-flow-mcp.cmd
```

POSIX launchers use a Python shebang and resolve the repository virtual environment. Windows launchers call the same module.

Fallback strategy:

```text
uv run --project ${PLUGIN_ROOT} python -m sft_video_flow.mcp_server
```

The fallback is documented for clients that cannot launch plugin-relative executables.

## 9. Release process

1. Run unit, integration, frontend, and packaging tests.
2. Build a wheel and source distribution.
3. Validate `plugin.json` and `mcp.json` against Agent Plugins v1 schemas.
4. Run `hermes plugins doctor`.
5. Run `claude plugin validate`.
6. Test a clean install in a temporary home directory.
7. Create a signed Git tag.
8. Publish GitHub release notes with hash and install commands.

## 10. Public repository policy

The repository is public under MIT. Never commit tokens, cookies, customer data, production database dumps, or local media. Use environment variables or an untracked local `.env` file. Review bundled project instructions before each public release.