"""OAuth session resources."""

from __future__ import annotations

from typing_extensions import Any, Iterable, Protocol, runtime_checkable

from ..resources import Resource, ResourceSequence, _Destroyable, _ResourceSequence


class Session(Resource, Protocol):
    """OAuth session resource."""

    def destroy(self) -> None:
        """Destroy the OAuth session.

        Warnings
        --------
        This operation is irreversible.
        """
        ...


@runtime_checkable
class Sessions(ResourceSequence[Session], Protocol):
    """The OAuth sessions on a server."""

    def fetch(self, *, all: bool = ...) -> Iterable[Session]:  # noqa: A002
        """Fetch OAuth sessions.

        Parameters
        ----------
        all : bool, optional
            Fetch the sessions of every user, not only your own. Requires administrator
            privileges.

        Returns
        -------
        Iterable[Session]
        """
        ...

    def find(self, uid: str, /) -> Session:
        """Find an OAuth session by its identifier.

        Parameters
        ----------
        uid : str
            The session's `guid`.

        Returns
        -------
        Session
        """
        ...

    def find_by(self, **conditions: Any) -> Session | None:
        """Find the first OAuth session matching the specified conditions.

        There is no implied ordering, so if order matters, you should specify it yourself.

        Parameters
        ----------
        **conditions : Any
            Field values the session must have.

        Returns
        -------
        Session | None
            The first session matching the conditions, or `None` if no match is found.
        """
        ...


class _Session(_Destroyable, Session):
    pass


class _Sessions(_ResourceSequence, Sessions):
    _resource_class = _Session
