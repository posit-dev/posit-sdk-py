# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

The `posit-sdk` is a Python SDK for Posit's professional products: **Posit Connect** (`src/posit/connect/`) and **Posit Workbench** (`src/posit/workbench/`). Connect is the primary, mature product; Workbench support is early-stage.

## Commands

All development uses `uv` for package management and a `Makefile` for tasks. A `.venv` virtual environment is expected.

| Command | Purpose |
|---|---|
| `make dev` | Install in editable mode with all dev dependencies |
| `make test` | Run unit tests with coverage (`pytest`) |
| `make lint` | Lint (`ruff check` + `pyright`) |
| `make fmt` | Auto-format (`ruff check --fix` + `ruff format`) |
| `make build` | Build wheel distribution |
| `make it` | Run integration tests (requires Docker and a license at `integration/license.lic`; see `integration/README.md`) |
| `make` | Run all: dev, test, lint, build |

**Run a single test:**
```bash
uv run pytest tests/posit/connect/test_content.py::TestContentItemDestroy::test -s
```

## Architecture

Vocabulary is defined in `GLOSSARY.md`; decisions are recorded in `adr/`.

### Client and Context

- **`Client`** (`client.py`) — Entry point. Holds a `requests.Session` as `client.session` and sends requests through it with `request`, `get`, `post`, `put`, `patch` and `delete`, which take paths relative to the API root. Resource sequences and the other entry points are properties (`client.content`, `client.users`, `client.oauth`).
- **`Context`** (`context.py`) — Holds a weak reference back to the `Client`. Lazily fetches and caches the server version. Passed to every resource and resource sequence as `_ctx`.

### Resources

Connect has one resource style, the Protocol style (`adr/0001`). The shared base is `src/posit/connect/resources.py`.

- **Public types are Protocols.** A resource extends `Resource` and a resource sequence extends `ResourceSequence`. They carry the docstrings, can be used in type hints and cannot be constructed.
- **Behaviour lives in private classes.** `_Name(_Resource, Name)` and `_Names(_ResourceSequence, Names)` with `_resource_class = _Name`. Write a private class only when there is behaviour to put in it; `jobs.py` is the smallest example.
- **A resource is a mapping of its fields**, read by key (`item["key"]`). `_Resource` is a dict with `_ctx` and `_path`. `update` and `destroy` are opt-in: a resource has one only if its Protocol declares it, and its private class then extends `_Updatable` or `_Destroyable`, or writes its own.
- **A resource sequence** is iterated, indexed and measured directly. Its Protocol declares whichever of `fetch` (many, narrowed by conditions), `find` (the one with this identifier), `find_by` (first match or `None`) and `create` Connect supports for it. It fetches once, on first use; each accessor builds a new sequence on every access (`adr/0002`).
- **A single child resource** is a property that returns the resource or `None` (`adr/0003`), such as `content.vanity`.

Workbench (`src/posit/workbench/`) has its own, smaller `resources.py` and does not follow these rules.

### Version Gating

The `@requires(version)` decorator (in `context.py`) gates methods by Connect server version. It compares `ctx.version` against the required version and raises `RuntimeError` if the server is too old. On a resource the gate goes on the private class, and the Protocol states the minimum version in its docstring.

### Pagination

A resource sequence Connect pages by offset extends `_PaginatedResourceSequence`, which uses `Paginator` (`paginator.py`); one paged by cursor extends `_CursorPaginatedResourceSequence`, which uses `CursorPaginator` (`cursors.py`). Pages are requested lazily, each at most once: indexing from the start, early exit from iteration and `find_by` cost only the pages they reach, while `len`, `repr`, negative indexes and open-ended slices read every page.

## Testing

- Unit tests are in `tests/posit/`, mirroring the `src/posit/` structure.
- HTTP mocking uses the `responses` library with the `@responses.activate` decorator.
- Mock API responses are JSONC files stored in `tests/posit/connect/__api__/`, loaded via helpers in `tests/posit/connect/api.py` (`load_mock`, `load_mock_dict`, `load_mock_list`).
- Test `Client` instantiation: `Client("https://connect.example", "12345")` — no real server needed.
- Tests start from a `Client` and use resources as a user would. They assert what a call returns and which requests it made, not which private class came back.
- Integration tests live in `integration/` and run against real Connect instances across many versions.

## Style

- **Ruff** handles all linting and formatting (line length: 99).
- **Pyright** for type checking.
- **NumPy-style docstrings** (used by quartodoc for API reference docs).
- `from __future__ import annotations` is used in all source files.
- `typing-extensions` provides typing features that are not available in all supported Python versions.
- Pre-commit hooks run `make fmt lint` (enable with `pre-commit install`).
- Conventional commit messages are enforced by CI.
