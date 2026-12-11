"""Vanity URL resources."""

from __future__ import annotations

from typing_extensions import (
    TYPE_CHECKING,
    Callable,
    Iterable,
    NotRequired,
    Optional,
    Protocol,
    Required,
    TypedDict,
    Unpack,
    runtime_checkable,
)

from .errors import ClientError
from .resources import (
    BaseResource,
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
    _after_destroy: Optional[Callable[[], None]] = None

    def __init__(self, ctx: Context, path: str, /, **attributes) -> None:
        # A vanity has a field named `path`, which the base initializer would
        # take as the endpoint path.
        self._ctx = ctx
        self._path = path
        dict.__init__(self, **attributes)

    def destroy(self) -> None:
        super().destroy()
        if self._after_destroy:
            self._after_destroy()


class _Vanities(_ResourceSequence, Vanities):
    _resource_class = _Vanity

    def _to_resource(self, result: dict) -> _Vanity:
        # Connect addresses a vanity through its content item, not under the sequence's path.
        return _Vanity(self._ctx, _vanity_path(result[self._uid]), **result)

    def find(self, content_guid: str, /) -> Vanity:  # pyright: ignore[reportIncompatibleMethodOverride]
        response = self._ctx.client.get(_vanity_path(content_guid))
        return self._to_resource(response.json())


class VanityMixin(BaseResource):
    """Mixin class to add a vanity attribute to a resource."""

    class HasGuid(TypedDict):
        """Has a guid."""

        guid: Required[str]

    def __init__(self, ctx: Context, **kwargs: Unpack[HasGuid]):
        super().__init__(ctx, **kwargs)
        self._content_guid = kwargs["guid"]
        self._vanity: Optional[_Vanity] = None

    @property
    def vanity(self) -> Optional[str]:
        """Get the vanity."""
        if self._vanity:
            return self._vanity["path"]

        try:
            self._vanity = self._find_vanity()
            self._vanity._after_destroy = self.reset_vanity
            return self._vanity["path"]
        except ClientError as e:
            if e.http_status == 404:
                return None
            raise e

    @vanity.setter
    def vanity(self, value: str) -> None:
        """Set the vanity.

        Parameters
        ----------
        value : str
            The vanity path.

        Note
        ----
        This action requires owner or administrator privileges.

        See Also
        --------
        create_vanity
        """
        self._vanity = self._create_vanity(path=value)
        self._vanity._after_destroy = self.reset_vanity

    @vanity.deleter
    def vanity(self) -> None:
        """Destroy the vanity.

        Warnings
        --------
        This operation is irreversible.

        Note
        ----
        This action requires owner or administrator privileges.

        See Also
        --------
        reset_vanity
        """
        # Populate value
        self.vanity  # noqa: B018

        if self._vanity:
            self._vanity.destroy()
        self.reset_vanity()

    def reset_vanity(self) -> None:
        """Unload the cached vanity.

        Forces the next access, if any, to query the vanity from the Connect server.
        """
        self._vanity = None

    class CreateVanityRequest(TypedDict, total=False):
        """A request schema for creating a vanity."""

        path: Required[str]
        """The vanity path (e.g., 'my-dashboard')"""

        force: NotRequired[bool]
        """Whether to force creation of the vanity"""

    def create_vanity(self, **kwargs: Unpack[CreateVanityRequest]) -> Vanity:
        """Create a vanity.

        Parameters
        ----------
        path : str, required
            The path for the vanity.
        force : bool, not required
            Whether to force the creation of the vanity. When True, any other vanity with the same path will be deleted.

        Warnings
        --------
        If setting force=True, the destroy operation performed on the other vanity is irreversible.
        """
        return self._create_vanity(**kwargs)

    def find_vanity(self) -> Vanity:
        """Find the vanity.

        Returns
        -------
        Vanity
        """
        return self._find_vanity()

    def _create_vanity(self, **kwargs: Unpack[CreateVanityRequest]) -> _Vanity:
        response = self._ctx.client.put(_vanity_path(self._content_guid), json=kwargs)
        return self._to_vanity(response.json())

    def _find_vanity(self) -> _Vanity:
        response = self._ctx.client.get(_vanity_path(self._content_guid))
        return self._to_vanity(response.json())

    def _to_vanity(self, result: dict) -> _Vanity:
        return _Vanity(self._ctx, _vanity_path(self._content_guid), **result)
