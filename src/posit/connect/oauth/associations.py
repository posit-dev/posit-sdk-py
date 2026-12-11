"""OAuth association resources."""

from __future__ import annotations

from typing_extensions import TYPE_CHECKING, Iterable, Optional, Protocol, runtime_checkable

from ..resources import Resource, ResourceSequence, _ResourceSequence
from ._matching import matches_exact, matches_pattern

if TYPE_CHECKING:
    from ..oauth import types


class Association(Resource, Protocol):
    """The link between a content item and an OAuth integration."""


@runtime_checkable
class IntegrationAssociations(ResourceSequence[Association], Protocol):
    """The associations of an OAuth integration."""

    def fetch(self) -> Iterable[Association]:
        """Fetch all associations.

        Returns
        -------
        Iterable[Association]
        """
        ...

    def find_by(
        self,
        integration_type: Optional[types.OAuthIntegrationType | str] = None,
        auth_type: Optional[types.OAuthIntegrationAuthType | str] = None,
        name: Optional[str] = None,
        description: Optional[str] = None,
        guid: Optional[str] = None,
    ) -> Association | None:
        """Find the first association matching the specified conditions.

        Parameters
        ----------
        integration_type : Optional[types.OAuthIntegrationType | str]
            The type of the integration (e.g., "aws", "azure").
        auth_type : Optional[types.OAuthIntegrationAuthType | str]
            The authentication type of the integration (e.g., "Viewer", "Service Account").
        name : Optional[str]
            A regex pattern to match the integration name. For exact matches, use `^` and `$`. For example,
            `^My Integration$` will match only "My Integration".
        description : Optional[str]
            A regex pattern to match the integration description. For exact matches, use `^` and `$`. For example,
            `^My Integration Description$` will match only "My Integration Description".
        guid : Optional[str]
            The unique identifier of the integration.

        Returns
        -------
        Association | None
            The first matching association, or None if no match is found.
        """
        ...


@runtime_checkable
class ContentItemAssociations(ResourceSequence[Association], Protocol):
    """The associations of a content item."""

    def fetch(self) -> Iterable[Association]:
        """Fetch all associations.

        Returns
        -------
        Iterable[Association]
        """
        ...

    def find_by(
        self,
        integration_type: Optional[types.OAuthIntegrationType | str] = None,
        auth_type: Optional[types.OAuthIntegrationAuthType | str] = None,
        name: Optional[str] = None,
        description: Optional[str] = None,
        guid: Optional[str] = None,
    ) -> Association | None:
        """Find the first association matching the specified conditions.

        Parameters
        ----------
        integration_type : Optional[types.OAuthIntegrationType | str]
            The type of the integration (e.g., "aws", "azure").
        auth_type : Optional[types.OAuthIntegrationAuthType | str]
            The authentication type of the integration (e.g., "Viewer", "Service Account").
        name : Optional[str]
            A regex pattern to match the integration name. For exact matches, use `^` and `$`. For example,
            `^My Integration$` will match only "My Integration".
        description : Optional[str]
            A regex pattern to match the integration description. For exact matches, use `^` and `$`. For example,
            `^My Integration Description$` will match only "My Integration Description".
        guid : Optional[str]
            The unique identifier of the integration.

        Returns
        -------
        Association | None
            The first matching association, or None if no match is found.
        """
        ...

    def update(self, integration_guid: str | list[str]) -> None:
        """Set the content item's associations, replacing any it already has.

        Parameters
        ----------
        integration_guid : str | list[str]
            The unique identifier of one integration, or of several.
        """
        ...

    def destroy(self) -> None:
        """Remove every association from the content item."""
        ...


class _Associations(_ResourceSequence):
    def find_by(  # pyright: ignore[reportIncompatibleMethodOverride]
        self,
        integration_type: Optional[types.OAuthIntegrationType | str] = None,
        auth_type: Optional[types.OAuthIntegrationAuthType | str] = None,
        name: Optional[str] = None,
        description: Optional[str] = None,
        guid: Optional[str] = None,
    ) -> Association | None:
        def matches(association: Association) -> bool:
            return (
                (
                    integration_type is None
                    or matches_exact(association, "oauth_integration_template", integration_type)
                )
                and (
                    auth_type is None
                    or matches_exact(association, "oauth_integration_auth_type", auth_type)
                )
                and (name is None or matches_pattern(association, "oauth_integration_name", name))
                and (
                    description is None
                    or matches_pattern(association, "oauth_integration_description", description)
                )
                and (guid is None or matches_exact(association, "oauth_integration_guid", guid))
            )

        return next((a for a in self.fetch() if matches(a)), None)


class _IntegrationAssociations(_Associations, IntegrationAssociations):
    pass


class _ContentItemAssociations(_Associations, ContentItemAssociations):
    def update(self, integration_guid: str | list[str]) -> None:
        guids = [integration_guid] if isinstance(integration_guid, str) else integration_guid
        data = [{"oauth_integration_guid": guid} for guid in guids]
        self._ctx.client.put(self._path, json=data)

    def destroy(self) -> None:
        self._ctx.client.put(self._path, json=[])
