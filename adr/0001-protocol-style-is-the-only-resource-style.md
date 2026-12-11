# Protocol style is the only resource style

`posit.connect` grew three ways of defining a resource (classic `BaseResource` + `Resources`, `Active` with injected paths, and Protocols over a generic `_Resource`/`_ResourceSequence`), and git history never said which was preferred: the newest resource at the time of writing (schedules) was still written in the classic style. We decided that the Protocol style is the only one, that every resource is migrated to it in a single breaking release, and that `BaseResource`, `Resources` and `Active` are deleted at the end so a fourth style cannot appear.

Public types are Protocols. Behaviour specific to one resource lives in a private subclass of the generic base (the shape `metrics/hits.py` already used), not in a public concrete class. Every resource can be read as a mapping of its fields, but `update` and `destroy` are opt-in: a resource has one only if its Protocol declares it, because not every resource has those endpoints in Connect and an inherited method would send a request Connect rejects. ADRs live in top-level `adr/` because `docs/` is a Quarto site that publishes everything in it.

## Considered Options

- **Keep the classic style and migrate the Protocol modules back.** Rejected: every classic module hand-writes its own path building, response wrapping and method names, which is how the names drifted apart.
- **Migrate with deprecated aliases** (`get`, `find_one`, `delete`, `count`, attribute access). Rejected: breaking changes are acceptable, and aliases would keep two vocabularies alive indefinitely.

## Consequences

- One vocabulary: iterate or `fetch(**conditions)` for many, `find(uid)` for one, `find_by(**conditions)` for the first match, `create`, `update`, `destroy`. `find()` no longer returns a list.
- Public classes such as `User` and `Bundle` stop being constructible or usable with `isinstance`.
- Attribute access to fields (`user.guid`) is removed, as its deprecation warning promised.
- The Connect cookbook in `posit-dev/connect` installs the latest SDK and is not executed at build time, so it must be updated by hand and merged alongside the release.
