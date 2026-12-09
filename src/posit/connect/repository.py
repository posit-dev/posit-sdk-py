"""Repository resources."""

from __future__ import annotations

from packaging.version import Version
from typing_extensions import (
    TYPE_CHECKING,
    Optional,
    Protocol,
    overload,
    runtime_checkable,
)

from ._utils import update_dict_values
from .errors import ClientError
from .resources import Resource, _Resource

if TYPE_CHECKING:
    from .context import Context

# From this release, Connect keeps the polling value it is given instead of turning polling on
# after the first successful deployment.
_POLLING_HONORED_RELEASE = (2026, 12, 0)


# ContentItem Repository uses a PATCH method, not a PUT for updating.
class _ContentItemRepository(_Resource):
    def update(self, **attributes) -> None:
        response = self._ctx.client.patch(self._path, json=attributes)
        result = response.json()

        update_dict_values(self, **result)


@runtime_checkable
class ContentItemRepository(Resource, Protocol):
    """
    Content items GitHub repository information.

    See Also
    --------
    * Get info: https://docs.posit.co/connect/api/#get-/v1/content/-guid-/repository
    * Delete info: https://docs.posit.co/connect/api/#delete-/v1/content/-guid-/repository
    * Update info: https://docs.posit.co/connect/api/#patch-/v1/content/-guid-/repository
    """

    def destroy(self) -> None:
        """
        Delete the content's git repository location.

        See Also
        --------
        * https://docs.posit.co/connect/api/#delete-/v1/content/-guid-/repository
        """
        ...

    def update(
        self,
        *,
        repository: Optional[str] = None,
        branch: str = "main",
        directory: str = ".",
        polling: bool = False,
    ) -> None:
        """Update the content's repository.

        Parameters
        ----------
        repository: str, optional
            URL for the repository. Default is None.
        branch: str, optional
            The tracked Git branch. Default is 'main'.
        directory: str, optional
            Directory containing the content. Default is '.'
        polling: bool, optional
            Indicates that the Git repository is regularly polled. Default is False.

        Returns
        -------
        None

        See Also
        --------
        * https://docs.posit.co/connect/api/#patch-/v1/content/-guid-/repository
        """
        ...


class _RepositoryCreator(Protocol):
    def create(self, **attributes) -> ContentItemRepository: ...


def _put_repository(ctx: Context, path: str, attributes: dict) -> ContentItemRepository:
    response = ctx.client.put(path, json=attributes)
    return _ContentItemRepository(ctx, path, **response.json())


class _ServerPollingRepositoryCreator:
    """Creates repositories on servers that turn polling on after the first successful deployment."""

    def __init__(self, ctx: Context, path: str) -> None:
        self._ctx = ctx
        self._path = path

    def create(self, **attributes) -> ContentItemRepository:
        return _put_repository(self._ctx, self._path, attributes)


class _RequestedPollingRepositoryCreator:
    """Creates repositories on servers that keep the polling value they are given."""

    def __init__(self, ctx: Context, path: str) -> None:
        self._ctx = ctx
        self._path = path

    def create(self, **attributes) -> ContentItemRepository:
        return _put_repository(self._ctx, self._path, {"polling": True, **attributes})


def _repository_creator(ctx: Context, path: str) -> _RepositoryCreator:
    version = ctx.version
    # Compare releases so that pre-release builds of a release behave like that release.
    if version and Version(version).release < _POLLING_HONORED_RELEASE:
        return _ServerPollingRepositoryCreator(ctx, path)
    return _RequestedPollingRepositoryCreator(ctx, path)


class ContentItemRepositoryMixin:
    @property
    def repository(self: Resource) -> ContentItemRepository | None:
        try:
            path = f"v1/content/{self['guid']}/repository"
            response = self._ctx.client.get(path)
            result = response.json()
            return _ContentItemRepository(
                self._ctx,
                path,
                **result,
            )
        except ClientError:
            return None

    @overload
    def create_repository(
        self: Resource,
        /,
        *,
        repository: Optional[str] = None,
        branch: str = "main",
        directory: str = ".",
        polling: bool = True,
    ) -> ContentItemRepository: ...

    @overload
    def create_repository(self: Resource, /, **attributes) -> ContentItemRepository: ...

    def create_repository(self: Resource, /, **attributes) -> ContentItemRepository:
        """Create repository.

        Parameters
        ----------
        repository : str
            URL for the respository.
        branch : str, optional
            The tracked Git branch. Default is 'main'.
        directory : str, optional
            Directory containing the content. Default is '.'.
        polling : bool, optional
            Indicates that the Git repository is regularly polled. Default is True.

        Returns
        -------
        ContentItemRepository

        Notes
        -----
        Connect versions before 2026.12.0 turn polling on after the first successful
        deployment, whatever value is given here.
        """
        path = f"v1/content/{self['guid']}/repository"
        return _repository_creator(self._ctx, path).create(**attributes)
