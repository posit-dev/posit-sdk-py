"""Visit resources."""

from __future__ import annotations

from typing_extensions import Iterable, Protocol, runtime_checkable

from ..resources import Resource, ResourceSequence, _CursorPaginatedResourceSequence
from .rename_params import rename_params


class VisitEvent(Resource, Protocol):
    """A visit to static or rendered content.

    Fields
    ------
    content_guid : str
        The unique identifier of the content that was visited.
    user_guid : str | None
        The unique identifier of the user that visited, or `None` for an anonymous visit.
    variant_key : str | None
        The key of the variant that was visited, or `None` for static content.
    rendering_id : int | None
        The identifier of the rendering that was visited, or `None` for static content.
    bundle_id : int
        The identifier of the bundle that was visited.
    time : str
        The timestamp of the visit, in RFC 3339 format.
    data_version : int
        The version of the data.
    path : str
        The path requested by the user. Absent on Connect 2023.10 and earlier.
    """


@runtime_checkable
class Visits(ResourceSequence[VisitEvent], Protocol):
    """The visits to static and rendered content recorded by Connect."""

    def fetch(
        self,
        *,
        content_guid: str = ...,
        min_data_version: int = ...,
        start: str = ...,
        end: str = ...,
    ) -> Iterable[VisitEvent]:
        """Fetch the visits matching the specified conditions.

        Connect returns visits in pages. A page is requested when iteration reaches it.

        Parameters
        ----------
        content_guid : str, not required
            Only visits to the content with this unique identifier.
        min_data_version : int, not required
            Only visits recorded with at least this data version.
        start : str, not required
            Only visits at or after this timestamp, in RFC 3339 format.
            Example: "2025-05-01T00:00:00Z"
        end : str, not required
            Only visits at or before this timestamp, in RFC 3339 format.
            Example: "2025-05-02T00:00:00Z"

        Returns
        -------
        Iterable[VisitEvent]
            The visits matching the specified conditions.
        """
        ...

    def find_by(
        self,
        *,
        content_guid: str = ...,
        user_guid: str | None = ...,
        variant_key: str | None = ...,
        rendering_id: int | None = ...,
        bundle_id: int = ...,
        time: str = ...,
        data_version: int = ...,
        path: str = ...,
    ) -> VisitEvent | None:
        """Find the first visit whose fields match the specified conditions.

        There is no implied ordering, so if order matters, you should specify it yourself.

        Parameters
        ----------
        content_guid : str, not required
            The unique identifier of the content that was visited.
        user_guid : str | None, not required
            The unique identifier of the user that visited.
        variant_key : str | None, not required
            The key of the variant that was visited.
        rendering_id : int | None, not required
            The identifier of the rendering that was visited.
        bundle_id : int, not required
            The identifier of the bundle that was visited.
        time : str, not required
            The timestamp of the visit, in RFC 3339 format.
        data_version : int, not required
            The version of the data.
        path : str, not required
            The path requested by the user.

        Returns
        -------
        VisitEvent | None
            The first visit matching the specified conditions, or `None` if there is none.
        """
        ...


class _Visits(_CursorPaginatedResourceSequence, Visits):
    def fetch(self, **conditions):
        return super().fetch(**rename_params(conditions))
