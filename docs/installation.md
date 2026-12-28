# Installation

## Requirements

- Python 3.11 or higher
- An LLM provider account — Ollama (free tier available), OpenAI, Anthropic, or
  Google Gemini. The bootstrap wizard walks you through setting up any of them.

> **Note**: You no longer need Ollama pre-installed. On first launch, if no
> configuration is found, Yoker runs a bootstrap wizard that lets you choose
> your provider and writes `~/.yoker.toml` for you. See
> {doc}`Getting Started <guides/getting-started>` for the guided path.

## Install from PyPI

yoker-core is the SDK:

```bash
pip install yoker-core
```

Optional extras for content type detection using `python-magic`:

```bash
pip install yoker-core[magic]
```

For the interactive CLI experience, install the satellite command package —
or the umbrella dispatcher, which pulls it in:

```bash
pip install yoker-cli          # or: pip install "yoker[cli]"
yoker-cli chat                 # or: yoker cli chat
```

## Install from Source

```bash
git clone https://github.com/christophevg/yoker-core.git
cd yoker-core

# Create virtual environment and install with development dependencies
make env-dev
```

## Verify Installation

```python
import yoker
print(yoker.__version__)
```

For the CLI, run `yoker-cli chat` (bootstrap wizard launches on first use and
guides you through provider selection and model setup).

## Development Setup

```bash
# Run tests
make test

# Type checking and linting
make check

# Build documentation
make docs
```

## Dependencies

### Core Dependencies

- `clevis[tomlev]>=0.3.3` - Configuration system with CLI auto-generation
- `httpx>=0.25.0` - HTTP client (async, streaming)
- `litellm>=1.90.0` - Unified interface for OpenAI, Anthropic, Gemini, and 100+ providers
- `ollama>=0.6.0` - Native Ollama Python client
- `prompt_toolkit>=3.0.0` - Interactive input with multiline support
- `python-dotenv>=1.0.0` - `.env` file loading
- `rich>=14.0.0` - Rich terminal output
- `structlog>=23.3.0` - Structured logging
- `pyyaml>=6.0` - YAML parsing (for agent definitions)
- `pyfiglet>=1.0.4` - ASCII art welcome banner

### Optional Extras

- `magic` - Content type detection via `python-magic` (Unix) or `python-magic-bin` (Windows)

### Development Dependencies

- `pytest>=8.0.0` - Testing framework
- `pytest-cov>=5.0.0` - Coverage reporting
- `pytest-asyncio>=0.23.0` - Async test support
- `mypy>=1.13.0` - Type checking
- `ruff>=0.8.0` - Linting and formatting
- `tox>=4.0.0` - Multi-version testing
- `build>=1.0.0` - Package building
- `twine>=5.0.0` - PyPI publishing

## Next Steps

- {doc}`quickstart` - Get started with yoker
- {doc}`guides/getting-started` - From zero to your first agent session
- {doc}`models` - Curated model lists per provider