"""Repository resources."""

from __future__ import annotations

from typing_extensions import (
    Optional,
    Protocol,
    runtime_checkable,
)

from ._utils import update_dict_values
from .resources import Resource, _Destroyable


# ContentItem Repository uses a PATCH method, not a PUT for updating.
class _ContentItemRepository(_Destroyable):
    def update(self, **attributes) -> None:  # pyright: ignore[reportIncompatibleMethodOverride]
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
