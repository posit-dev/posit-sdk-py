# Resource sequences fetch once

A resource sequence originally issued a new request on every `len`, index and iteration, which was tolerable for jobs but not for users or content on a large server. We decided that a sequence fetches lazily on first use and keeps the result for its own lifetime.

This is safe because the properties that hand out sequences (`client.users`, `content.bundles`) build a new one on every access, so fresh data is one property access away. The trade-off is that a sequence held in a variable is a snapshot: it does not see resources created or destroyed after it was first read.

Where Connect returns a sequence in pages, by offset or by cursor, the pages are read lazily: a page is requested when something first reads that far, and kept. `seq[0]`, an early `break` and `find_by` cost one page; `len`, `repr`, a negative index and an open-ended slice read every remaining page. If a page request fails, the sequence forgets what it read and starts again on next use, because a half-read sequence would otherwise look complete.

## Considered Options

- **Read every page at first use.** Rejected: taking the first of 20,000 users would cost 40 requests, and an unfiltered read of visits would pull the whole history.

- **Always re-fetch.** Rejected: `for x in seq` followed by `len(seq)` costs two requests, and `list(seq)` already cost two on its own.
- **Cache with explicit invalidation** (a `refresh()` method, or invalidating on `create`). Rejected for now: more surface than the problem needs while sequences are this cheap to re-obtain.
