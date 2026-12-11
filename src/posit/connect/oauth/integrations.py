"""OAuth integration resources."""

from __future__ import annotations

import posixpath

from typing_extensions import (
    TYPE_CHECKING,
    Any,
    Iterable,
    Optional,
    Protocol,
    runtime_checkable,
)

from ..resources import Resource, ResourceSequence, _Destroyable, _ResourceSequence
from ._matching import contains_key_values, matches_exact, matches_pattern
from .associations import IntegrationAssociations, _IntegrationAssociations

if TYPE_CHECKING:
    from ..oauth import types


class Integration(Resource, Protocol):
    """OAuth integration resource."""

    @property
    def associations(self) -> IntegrationAssociations:
        """The associations between this integration and content items."""
        ...

    def destroy(self) -> None:
        """Destroy the OAuth integration.

        Warnings
        --------
        This operation is irreversible.
        """
        ...

    def update(
        self,
        *,
        name: str = ...,
        description: str = ...,
        config: dict = ...,
        **attributes: Any,
    ) -> None:
        """Update the OAuth integration.

        Parameters
        ----------
        name : str, optional
        description : str, optional
        config : dict, optional
        """
        ...


@runtime_checkable
class Integrations(ResourceSequence[Integration], Protocol):
    """The OAuth integrations on a server."""

    def create(
        self,
        *,
        name: str,
        template: str,
        config: dict,
        description: Optional[str] = ...,
        **attributes: Any,
    ) -> Integration:
        """Create an OAuth integration.

        Parameters
        ----------
        name : str
        description : Optional[str]
        template : str
        config : dict

        Returns
        -------
        Integration
        """
        ...

    def fetch(self) -> Iterable[Integration]:
        """Fetch all OAuth integrations.

        Returns
        -------
        Iterable[Integration]
        """
        ...

    def find(self, uid: str, /) -> Integration:
        """Find an OAuth integration by its identifier.

        Parameters
        ----------
        uid : str
            The integration's `guid`.

        Returns
        -------
        Integration
        """
        ...

    def find_by(
        self,
        integration_type: Optional[types.OAuthIntegrationType | str] = None,
        auth_type: Optional[types.OAuthIntegrationAuthType | str] = None,
        name: Optional[str] = None,
        description: Optional[str] = None,
        guid: Optional[str] = None,
        config: Optional[dict] = None,
    ) -> Integration | None:
        """Find the first OAuth integration matching the specified conditions.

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
        config : Optional[dict]
            A dictionary of configuration key-value pairs to match against the integration's config. This will
            vary based on the integration type.

        Returns
        -------
        Integration | None
            The first matching integration, or None if no match is found.
        """
        ...


class _Integration(_Destroyable, Integration):
    @property
    def associations(self) -> IntegrationAssociations:
        path = posixpath.join(self._path, "associations")
        return _IntegrationAssociations(self._ctx, path, uid="app_guid")

    # Connect updates an integration with PATCH, so `_Updatable` (PUT) does not fit.
    def update(self, **attributes: Any) -> None:  # pyright: ignore[reportIncompatibleMethodOverride]
        response = self._ctx.client.patch(self._path, json=attributes)
        super().update(**response.json())


class _Integrations(_ResourceSequence, Integrations):
    _resource_class = _Integration

    def find_by(  # pyright: ignore[reportIncompatibleMethodOverride]
        self,
        integration_type: Optional[types.OAuthIntegrationType | str] = None,
        auth_type: Optional[types.OAuthIntegrationAuthType | str] = None,
        name: Optional[str] = None,
        description: Optional[str] = None,
        guid: Optional[str] = None,
        config: Optional[dict] = None,
    ) -> Integration | None:
        def matches(integration: Integration) -> bool:
            return (
                (
                    integration_type is None
                    or matches_exact(integration, "template", integration_type)
                )
                and (auth_type is None or matches_exact(integration, "auth_type", auth_type))
                and (name is None or matches_pattern(integration, "name", name))
                and (
                    description is None or matches_pattern(integration, "description", description)
                )
                and (guid is None or matches_exact(integration, "guid", guid))
                and (config is None or contains_key_values(integration, "config", config))
            )

        return next((i for i in self.fetch() if matches(i)), None)
