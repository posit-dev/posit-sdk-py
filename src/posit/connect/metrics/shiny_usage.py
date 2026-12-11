"""Shiny usage resources."""

from __future__ import annotations

from typing_extensions import Iterable, Protocol, runtime_checkable

from ..resources import Resource, ResourceSequence, _CursorPaginatedResourceSequence
from .rename_params import rename_params


class ShinyUsageEvent(Resource, Protocol):
    """A session of a Shiny application.

    Fields
    ------
    content_guid : str
        The unique identifier of the application that was used.
    user_guid : str | None
        The unique identifier of the user of the session, or `None` for an anonymous session.
    started : str
        The timestamp at which the session started, in RFC 3339 format.
    ended : str
        The timestamp at which the session ended, in RFC 3339 format.
    data_version : int
        The version of the data.
    """


@runtime_checkable
class ShinyUsage(ResourceSequence[ShinyUsageEvent], Protocol):
    """The sessions of Shiny applications recorded by Connect."""

    def fetch(
        self,
        *,
        content_guid: str = ...,
        min_data_version: int = ...,
        start: str = ...,
        end: str = ...,
    ) -> Iterable[ShinyUsageEvent]:
        """Fetch the Shiny sessions matching the specified conditions.

        Connect returns sessions in pages. A page is requested when iteration reaches it.

        Parameters
        ----------
        content_guid : str, not required
            Only sessions of the application with this unique identifier.
        min_data_version : int, not required
            Only sessions recorded with at least this data version.
        start : str, not required
            Only sessions that ended at or after this timestamp, in RFC 3339 format.
            Example: "2025-05-01T00:00:00Z"
        end : str, not required
            Only sessions that started at or before this timestamp, in RFC 3339 format.
            Example: "2025-05-02T00:00:00Z"

        Returns
        -------
        Iterable[ShinyUsageEvent]
            The Shiny sessions matching the specified conditions.
        """
        ...

    def find_by(
        self,
        *,
        content_guid: str = ...,
        user_guid: str | None = ...,
        started: str = ...,
        ended: str = ...,
        data_version: int = ...,
    ) -> ShinyUsageEvent | None:
        """Find the first Shiny session whose fields match the specified conditions.

        There is no implied ordering, so if order matters, you should specify it yourself.

        Parameters
        ----------
        content_guid : str, not required
            The unique identifier of the application that was used.
        user_guid : str | None, not required
            The unique identifier of the user of the session.
        started : str, not required
            The timestamp at which the session started, in RFC 3339 format.
        ended : str, not required
            The timestamp at which the session ended, in RFC 3339 format.
        data_version : int, not required
            The version of the data.

        Returns
        -------
        ShinyUsageEvent | None
            The first Shiny session matching the specified conditions, or `None` if there is none.
        """
        ...


class _ShinyUsage(_CursorPaginatedResourceSequence, ShinyUsage):
    def fetch(self, **conditions):
        return super().fetch(**rename_params(conditions))
