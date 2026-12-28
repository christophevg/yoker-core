# CLI Reference

The interactive CLI commands — `chat`, `run`, `loop`, and `init` — belong to
the [yoker-cli](https://yoker-cli.readthedocs.io/) satellite package (see its
[command reference](
https://yoker-cli.readthedocs.io/en/latest/cli/)). This page documents the
utility commands that remain part of the SDK distribution.

All commands are exposed through the umbrella dispatcher's namespaces, e.g.
`yoker config …` with `yoker-core` installed.

## `yoker inspect <source>` — Read-Only Source Report

Display a human-readable report about a source without executing any code.
No trust gate is required — safe to run on untrusted sources.

**Usage:**

```bash
yoker inspect <source>
# via the umbrella dispatcher:
yoker inspect <source>
```

**Flags:**

| Flag | Effect |
|------|--------|
| `--source <source>` | Source to inspect (positional alternative) |

**Examples:**

```bash
yoker inspect pkgq
yoker inspect ./my-folder
yoker inspect https://github.com/owner/repo
```

**Report contents:**

- **What it contains**: skills (names), agent definitions (names), tools
  (declared `tools_module` — listed but not imported)
- **What it uses**: dependencies from `pyproject.toml`, `tools_module`
  declaration
- **What it does**: the agent and prompt from the manifest's `[run]` section
- **Config overrides**: any config fields the manifest overrides

For module sources, the Python `__YOKER_MANIFEST__` cannot be discovered
without importing the package, so the report notes that trust is required.

## `yoker config` — Display Effective Configuration

Load the merged config (user TOML + project TOML + CLI args) and print it.
API keys are masked by default.

**Usage:**

```bash
yoker config [OPTIONS]
```

**Key flags:**

| Flag | Effect |
|------|--------|
| `--json` | Output as JSON instead of TOML |
| `--show-path` | Print the config file paths that were found |
| `--reveal` | Show API key values in full (masked by default) |

All Config flags are also available, so CLI overrides are reflected in the
output.

**Examples:**

```bash
yoker config              # print config as TOML
yoker config --json       # print config as JSON
yoker config --show-path  # print config file paths
yoker config --reveal     # show API keys unmasked
yoker config --backend-ollama-model qwen3.5:cloud  # reflect CLI override
```

## `yoker container <source>` — Generate Container Setup

Generate a Dockerfile (or Containerfile for podman) and ignore file for
running a yoker agentic package in a container.

**Usage:**

```bash
yoker container <source> [OPTIONS]
```

**Flags:**

| Flag | Default | Effect |
|------|---------|--------|
| `--source <source>` | — | Source to containerize |
| `--engine {docker,podman}` | docker | Container engine |
| `--output-dir <path>` | `.` | Where to write generated files |
| `--base-image <image>` | `python:3.12-slim` | Base image |
| `--compose` | off | Also generate `docker-compose.yml` |

**Examples:**

```bash
yoker container pkgq                          # generate Dockerfile
yoker container pkgq --engine podman          # generate Containerfile
yoker container pkgq --output-dir ./container/ # custom output directory
yoker container pkgq --compose                # also generate docker-compose.yml
yoker container ./my-folder                    # containerize a folder
yoker container https://github.com/x/y         # containerize a GitHub repo
```

**Security:** the generated Dockerfile uses JSON-array form exclusively for
`RUN`/`ENTRYPOINT` (no shell-form injection risk), includes a non-root `USER`
directive (`USER 1000`), pins the yoker version (`pip install yoker==<version>`),
and does not copy `~/.yoker.toml` or API keys into the image. A
`.dockerignore`/`.containerignore` is generated excluding secrets, `.git`,
`__pycache__`, etc. For GitHub sources, the Dockerfile pins to the resolved
commit SHA.

## Global Behavior

### `--with` Plugin Loading

The `--with <package>` flag loads plugin packages. It is parsed before
command dispatch and works from any command position. Plugin packages must
be trusted in your config (see [Plugins](plugins.md)).

```bash
yoker-cli --with pkgq chat          # interactive commands: yoker-cli's surface
yoker inspect ./my-folder --with other-plugin
```

### Configuration Discovery

Config files are auto-discovered in this order:

1. `./yoker.toml` (current directory)
2. `~/.yoker.toml` (user home directory)
3. Built-in defaults
