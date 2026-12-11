"""Metric resources."""

from __future__ import annotations

import posixpath

from typing_extensions import TYPE_CHECKING

from ..context import requires
from .hits import Hits, _Hits
from .shiny_usage import ShinyUsage, _ShinyUsage
from .usage import Usage, _Usage
from .visits import Visits, _Visits

if TYPE_CHECKING:
    from ..context import Context


class Metrics:
    """The measurements Connect records about how content is used.

    Attributes
    ----------
    usage : Usage
        Visits and Shiny sessions, in one common shape.
    visits : Visits
        Visits to static and rendered content.
    shiny_usage : ShinyUsage
        Sessions of Shiny applications.
    hits : Hits
        Hits on any content. Requires Connect 2025.04.0 or later.
    """

    def __init__(self, ctx: Context) -> None:
        self._ctx = ctx
        self._path = "v1/instrumentation"

    @property
    def usage(self) -> Usage:
        return _Usage(self._ctx, self._path)

    @property
    def visits(self) -> Visits:
        return _Visits(self._ctx, posixpath.join(self._path, "content/visits"))

    @property
    def shiny_usage(self) -> ShinyUsage:
        return _ShinyUsage(self._ctx, posixpath.join(self._path, "shiny/usage"))

    @property
    @requires(version="2025.04.0")
    def hits(self) -> Hits:
        return _Hits(self._ctx, posixpath.join(self._path, "content/hits"), uid="id")
