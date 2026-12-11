---
name: migrate-resource
description: Migrate one posit.connect resource module from the classic style to the Protocol style, verified against a real Connect server. Use when asked to migrate a Connect resource (for example "migrate vanities") as part of the 1.0 Protocol migration.
---

# Migrate one resource to the Protocol style

Input: one module under `src/posit/connect/` (for example `vanities`). Migrate that module only.

Read first:

- `GLOSSARY.md` for the vocabulary (resource, resource sequence, fetch, find, find by, destroy).
- `adr/0001-protocol-style-is-the-only-resource-style.md` and `adr/0002-resource-sequences-fetch-once.md`.
- `src/posit/connect/bundles.py` and its tests. Bundles is the reference migration: copy its shape.

## Rules

- Work on a branch named `protocol-migration-{name}`, where `{name}` is the module (for example `protocol-migration-tasks`). Never commit to `protocol-migration` directly, and never merge the pull request.
- Do not edit `src/posit/connect/resources.py`. If the resource needs something the shared base cannot do, stop and report what is missing and why.
- Do not edit the `posit-dev/connect` repository. Only list what needs to change there.
- No aliases for removed names (`get`, `find_one`, `count`, `delete`, attribute access).
- Keep the HTTP requests the module makes unchanged: same methods, paths, parameters and bodies.

## Steps

### 0. Branch

Start from an up-to-date `protocol-migration` and create the branch:

```bash
git switch protocol-migration && git pull && git switch -c protocol-migration-{name}
```

If the working tree has uncommitted changes, stop and report them instead of switching.

### 1. Green baseline on the unmigrated code

The integration test lives at `integration/tests/posit/connect/test_<module>.py`.

1. List every public method of the module's resource and resource sequence.
2. Extend the integration test so each one is exercised against the current code. Create the file if it does not exist, following `test_bundles.py`.
3. Run that file alone, from `integration/`, against the latest version in `integration/Makefile`:

   ```bash
   cd integration && CONNECT_VERSION=<latest> LICENSE=<licence file> uv run pytest tests/posit/connect/test_<module>.py -q
   ```

   The licence is `integration/license.lic` or another gitignored `*.lic` in that directory. Docker must be running.
4. Do not continue until it passes. If a test fails on unmigrated code, report it and stop.

### 2. Migrate the module

- Public types are Protocols: `Name(Resource, Protocol)` and `Names(ResourceSequence[Name], Protocol)`, the second marked `@runtime_checkable`. They carry the full NumPy-style docstrings. Declare `fetch`, `find`, `find_by` and `create` with this resource's own parameters, plus anything specific to it.
- Behaviour goes in private classes: `_Name(_Resource, Name)` and `_Names(_ResourceSequence, Names)` with `_resource_class = _Name`. Only write a private class if there is behaviour or an opt-in to put in it; otherwise use `_Resource` or `_ResourceSequence` directly. `jobs.py` is the smallest example.
- Inherited for free on the sequence: iteration, indexing, `len`, `fetch`, `find`, `find_by`, `create`. Override one only when its request differs (see `_Bundles.create`, which uploads a file), and build results with `self._to_resource(...)`.
- Inherited for free on the resource: the read-only mapping interface (`[]`, `get`, `in`, `keys`, `values`, `items`, iteration, `len`).
- `destroy` and `update` are opt-in. Declare each on the public Protocol only if Connect has the endpoint, and give the private class the matching base: `_Destroyable` for `destroy`, `_Updatable` for `update` (a `PUT` to the resource's path). If the endpoint uses another method or path, write the method on the private class instead (see `_ContentItemRepository.update`).
- Build paths from the path the object was given (`posixpath.join(self._path, ...)`), not from its fields.
- Keep `@requires(...)` gates on the private implementation.
- Renames: `find()` returning a list becomes iteration or `fetch()`; `get(uid)` becomes `find(uid)`; `find_one` and `count` are removed; `delete` becomes `destroy`; helper classes that only wrap a nested field are removed in favour of the plain mapping.
- Update whatever hands out the sequence (usually a property on `Client` or the content item) to construct the private sequence with its path and `uid`.
- Update callers elsewhere in `src/`. When this module calls into a module that is still classic, leave that call alone.

### 3. Tests

- Rewrite `tests/posit/connect/test_<module>.py` to the new interface. Keep the same mocked requests and fixtures and the same call-count assertions. Start every test from `Client`; never construct a private class.
- Update the integration test from step 1, changing only the renamed calls.
- Run `make fmt`, `make lint` and `make test`. All must pass.
- Re-run the step 1 integration command. It must pass.

### 4. Documentation

- Add a section for the resource to `docs/migrating-to-v1.qmd`, in the same form as the Bundles section: a Before/After table, then what is unchanged, new, and removed.
- Check the module is listed under `quartodoc.sections` in `docs/_quarto.yml`; add it if missing.

### 5. Cookbook impact

Search the Connect cookbook for calls this migration changed, excluding `docs/build/`:

```bash
grep -rnE "<patterns for the renamed calls>" <connect checkout>/docs <connect checkout>/examples --include=*.qmd --include=*.md --include=*.py | grep -v "/docs/build/"
```

If no local checkout of `posit-dev/connect` is available, use `gh search code --repo posit-dev/connect`.

### 6. Pull request

1. Commit on `protocol-migration-{name}` using Conventional Commits. The migration commit is `feat!: migrate {name} to the Protocol style`, with a `BREAKING CHANGE:` footer listing the renamed and removed calls.
2. Push the branch and open a pull request whose base is `protocol-migration`, not `main`:

   ```bash
   gh pr create --base protocol-migration --head protocol-migration-{name} --title "feat!: migrate {name} to the Protocol style"
   ```

   The title must be a Conventional Commit; CI checks it. Put the before → after table, the integration results and the cookbook impact list in the body.
3. Do not merge it. CI runs the integration suite across every supported Connect version on the pull request; report its state.

## Report

- The pull request URL.

- Baseline and final integration results (version, pass counts).
- `make test` and `make lint` results.
- Every public call that changed, as before → after.
- Cookbook files and lines that need the same change.
- Anything that did not fit: a type-check suppression you had to add, a base limitation, a behaviour difference, a call into a still-classic module.
