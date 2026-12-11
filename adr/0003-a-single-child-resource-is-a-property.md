# A single child resource is a property that is the resource or nothing

A content item has at most one vanity and at most one repository, and the SDK presented them differently: `content.vanity` was a cached path string with a setter, a deleter and a `reset_vanity()` to drop the cache, while `content.repository` was a resource or `None`. We decided that when a resource has at most one child of a kind, it hands the child out as a property that returns the resource or `None`, and creates it through a `create_<child>` method on the parent.

The property asks Connect on every access and keeps nothing, so it follows the same rule as resource sequences: fresh data is one property access away. Only a 404 means the child does not exist; any other error is raised, where `content.repository` used to report a 403 as "no repository". For the vanity this removes the setter, the deleter, `reset_vanity()` and `find_vanity()`: callers read `content.vanity["path"]` and call `content.vanity.destroy()`.

## Considered Options

- **Keep the vanity as a cached string with a setter and deleter.** Rejected: it was the only cache in the SDK that callers had to invalidate by hand, and nothing about the repository predicted it. Keeping it would have cost no change to the Connect cookbook, where four recipes use it.
- **A resource sequence of zero or one.** Rejected: a caller who wants the one child has to index or iterate, and an empty sequence says less than `None`. `content.schedule` has this shape and keeps it for now, because the schedule API is experimental and was settled separately.

## Consequences

- `content.vanity` returns a resource, not a string, which silently changes code that compares or prints it. The migration guide must call this out.
- Reading `content.vanity` twice costs two requests.
- A missing permission now raises from `content.repository` instead of returning `None`.
