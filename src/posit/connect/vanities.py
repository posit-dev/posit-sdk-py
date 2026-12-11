"""Vanity URL resources."""

from __future__ import annotations

from typing_extensions import (
    TYPE_CHECKING,
    Iterable,
    Protocol,
    runtime_checkable,
)

from .resources import (
    Resource,
    ResourceSequence,
    _Destroyable,
    _ResourceSequence,
)

if TYPE_CHECKING:
    from .context import Context


class Vanity(Resource, Protocol):
    """A vanity resource.

    Vanities maintain custom URL paths assigned to content.

    Warnings
    --------
    Vanity paths may only contain alphanumeric characters, hyphens, underscores, and slashes.

    Vanities cannot have children. For example, if the vanity path "/finance/" exists, the vanity path "/finance/budget/" cannot. But, if "/finance" does not exist, both "/finance/budget/" and "/finance/report" are allowed.

    The following vanities are reserved by Connect:
    - `/__`
    - `/favicon.ico`
    - `/connect`
    - `/apps`
    - `/users`
    - `/groups`
    - `/setpassword`
    - `/user-completion`
    - `/confirm`
    - `/recent`
    - `/reports`
    - `/plots`
    - `/unpublished`
    - `/settings`
    - `/metrics`
    - `/tokens`
    - `/help`
    - `/login`
    - `/welcome`
    - `/register`
    - `/resetpassword`
    - `/content`
    """

    def destroy(self) -> None:
        """Destroy the vanity.

        Warnings
        --------
        This operation is irreversible.

        Note
        ----
        This action requires administrator privileges.
        """
        ...


@runtime_checkable
class Vanities(ResourceSequence[Vanity], Protocol):
    """The vanities on a Connect server.

    Connect creates a vanity through its content item, so this sequence only reads.

    Notes
    -----
    Reading the vanities requires administrator privileges.
    """

    def fetch(self) -> Iterable[Vanity]:
        """Fetch all vanities.

        Returns
        -------
        Iterable[Vanity]
        """
        ...

    def find(self, content_guid: str, /) -> Vanity:
        """Find the vanity of a content item.

        Parameters
        ----------
        content_guid : str
            The unique identifier of the content item the vanity is assigned to.

        Returns
        -------
        Vanity
        """
        ...

    def find_by(
        self,
        *,
        path: str = ...,
        content_guid: str = ...,
        created_time: str = ...,
    ) -> Vanity | None:
        """Find the first vanity matching the specified conditions.

        There is no implied ordering, so if order matters, you should specify it yourself.

        Parameters
        ----------
        path : str, not required
            The vanity path, with its leading and trailing slashes (e.g., '/my-dashboard/').
        content_guid : str, not required
            The unique identifier of the content item the vanity is assigned to.
        created_time : str, not required
            RFC3339 timestamp indicating when the vanity was created.

        Returns
        -------
        Vanity | None
            The first vanity matching the conditions, or `None` if no match is found.
        """
        ...


def _vanity_path(content_guid: str) -> str:
    return f"v1/content/{content_guid}/vanity"


class _Vanity(_Destroyable, Vanity):
    def __init__(self, ctx: Context, path: str, /, **attributes) -> None:
        # A vanity has a field named `path`, which the base initializer would
        # take as the endpoint path.
        self._ctx = ctx
        self._path = path
        dict.__init__(self, **attributes)


class _Vanities(_ResourceSequence, Vanities):
    _resource_class = _Vanity

    def _to_resource(self, result: dict) -> _Vanity:
        # Connect addresses a vanity through its content item, not under the sequence's path.
        return _Vanity(self._ctx, _vanity_path(result[self._uid]), **result)

    def find(self, content_guid: str, /) -> Vanity:  # pyright: ignore[reportIncompatibleMethodOverride]
        response = self._ctx.client.get(_vanity_path(content_guid))
        return self._to_resource(response.json())
