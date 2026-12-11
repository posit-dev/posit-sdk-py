"""Usage resources."""

from __future__ import annotations

import posixpath

from typing_extensions import Any, Iterable, Protocol, runtime_checkable

from ..resources import Resource, ResourceSequence, _ResourceSequence
from .shiny_usage import ShinyUsageEvent, _ShinyUsage
from .visits import VisitEvent, _Visits


class UsageEvent(Resource, Protocol):
    """A visit to content or a session of a Shiny application, in one common shape.

    Fields
    ------
    content_guid : str
        The unique identifier of the content that was used.
    user_guid : str | None
        The unique identifier of the user, or `None` for anonymous use.
    variant_key : str | None
        The key of the variant that was visited. `None` for static content and Shiny sessions.
    rendering_id : int | None
        The identifier of the rendering that was visited. `None` for static content and Shiny
        sessions.
    bundle_id : int | None
        The identifier of the bundle that was visited. `None` for Shiny sessions.
    started : str
        The timestamp at which the use started, in RFC 3339 format.
    ended : str
        The timestamp at which the use ended, in RFC 3339 format. The same as `started` for a
        visit.
    data_version : int
        The version of the data.
    path : str | None
        The path requested by the user. `None` for Shiny sessions, and for visits recorded by
        Connect 2023.10 and earlier.
    """


@runtime_checkable
class Usage(ResourceSequence[UsageEvent], Protocol):
    """The visits and Shiny sessions recorded by Connect, visits first."""

    def fetch(
        self,
        *,
        content_guid: str = ...,
        min_data_version: int = ...,
        start: str = ...,
        end: str = ...,
    ) -> Iterable[UsageEvent]:
        """Fetch the usage events matching the specified conditions.

        Connect returns visits and Shiny sessions in pages. A page is requested when iteration
        reaches it, and Shiny sessions are requested only once every visit has been read.

        Parameters
        ----------
        content_guid : str, not required
            Only use of the content with this unique identifier.
        min_data_version : int, not required
            Only events recorded with at least this data version.
        start : str, not required
            Only use at or after this timestamp, in RFC 3339 format.
            Example: "2025-05-01T00:00:00Z"
        end : str, not required
            Only use at or before this timestamp, in RFC 3339 format.
            Example: "2025-05-02T00:00:00Z"

        Returns
        -------
        Iterable[UsageEvent]
            The usage events matching the specified conditions.
        """
        ...

    def find_by(
        self,
        *,
        content_guid: str = ...,
        user_guid: str | None = ...,
        variant_key: str | None = ...,
        rendering_id: int | None = ...,
        bundle_id: int | None = ...,
        started: str = ...,
        ended: str = ...,
        data_version: int = ...,
        path: str | None = ...,
    ) -> UsageEvent | None:
        """Find the first usage event whose fields match the specified conditions.

        There is no implied ordering, so if order matters, you should specify it yourself.

        Parameters
        ----------
        content_guid : str, not required
            The unique identifier of the content that was used.
        user_guid : str | None, not required
            The unique identifier of the user.
        variant_key : str | None, not required
            The key of the variant that was visited.
        rendering_id : int | None, not required
            The identifier of the rendering that was visited.
        bundle_id : int | None, not required
            The identifier of the bundle that was visited.
        started : str, not required
            The timestamp at which the use started, in RFC 3339 format.
        ended : str, not required
            The timestamp at which the use ended, in RFC 3339 format.
        data_version : int, not required
            The version of the data.
        path : str | None, not required
            The path requested by the user.

        Returns
        -------
        UsageEvent | None
            The first usage event matching the specified conditions, or `None` if there is none.
        """
        ...


def _from_visit(visit: VisitEvent) -> dict[str, Any]:
    return {
        "content_guid": visit["content_guid"],
        "user_guid": visit["user_guid"],
        "variant_key": visit.get("variant_key"),
        "rendering_id": visit["rendering_id"],
        "bundle_id": visit["bundle_id"],
        "started": visit["time"],
        "ended": visit["time"],
        "data_version": visit["data_version"],
        # Connect 2023.10 and earlier do not record the path of a visit.
        "path": visit.get("path"),
    }


def _from_shiny_usage(session: ShinyUsageEvent) -> dict[str, Any]:
    return {
        "content_guid": session["content_guid"],
        "user_guid": session["user_guid"],
        "variant_key": None,
        "rendering_id": None,
        "bundle_id": None,
        "started": session["started"],
        "ended": session["ended"],
        "data_version": session["data_version"],
        "path": None,
    }


class _Usage(_ResourceSequence, Usage):
    def _to_resource(self, result: dict) -> Any:
        # A usage event has no identifier, so it has no path of its own.
        return self._resource_class(self._ctx, self._path, **result)

    def fetch(self, **conditions) -> Iterable[UsageEvent]:
        visits = _Visits(self._ctx, posixpath.join(self._path, "content/visits"))
        shiny_usage = _ShinyUsage(self._ctx, posixpath.join(self._path, "shiny/usage"))
        # A generator, so the shiny usage request is made only once the visits run out.
        for visit in visits.fetch(**conditions):
            yield self._to_resource(_from_visit(visit))
        for session in shiny_usage.fetch(**conditions):
            yield self._to_resource(_from_shiny_usage(session))
