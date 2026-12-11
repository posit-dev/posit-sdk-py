"""Variant resources."""

from __future__ import annotations

import posixpath
import warnings

from typing_extensions import TYPE_CHECKING, Any, Iterable, Literal, Protocol, runtime_checkable

from .resources import Resource, ResourceSequence, _Resource, _ResourceSequence
from .schedules import Schedules, _Schedules
from .tasks import Task, _task_from_response

if TYPE_CHECKING:
    from .context import Context

# A variant is listed under its content item but addressed at the top level.
_VARIANTS_PATH = "variants"


class Variant(Resource, Protocol):
    """A rendering configuration of a content item.

    Rendered content, such as an R Markdown, Jupyter or Quarto document, has one
    default variant.
    """

    @property
    def schedules(self) -> Schedules:
        """The render schedule of this variant.

        Returns
        -------
        Schedules

        Warnings
        --------
        The schedule API is experimental and may change in future releases.

        Accessing this property emits a `FutureWarning`.
        """
        ...

    def render(self) -> Task:
        """Render the variant.

        Spawns an asynchronous task, which renders the variant.

        Returns
        -------
        Task
            The task for the rendering.

        Examples
        --------
        >>> task = variant.render()
        >>> task.wait_for()
        None
        """
        ...

    def send_mail(
        self, to: Literal["me", "collaborators", "collaborators_viewers"] = "me"
    ) -> None:
        """Send email for this variant.

        Parameters
        ----------
        to : Literal["me", "collaborators", "collaborators_viewers"], optional
            The recipient type for the email. Default is "me".

        Returns
        -------
        None

        Warnings
        --------
        This operation is experimental.
        """
        ...


@runtime_checkable
class Variants(ResourceSequence[Variant], Protocol):
    """The variants of a content item."""

    def fetch(self) -> Iterable[Variant]:
        """Fetch all variants of the content item.

        Returns
        -------
        Iterable[Variant]
        """
        ...

    def find(self, uid: int | str, /) -> Variant:
        """Find a variant by its identifier.

        Connect looks the identifier up across the whole server, so the variant
        found may belong to another content item.

        Parameters
        ----------
        uid : int | str
            Identifier of the variant to retrieve.

        Returns
        -------
        Variant
        """
        ...

    def find_by(self, **conditions: Any) -> Variant | None:
        """Find the first variant matching the specified conditions.

        There is no implied ordering, so if order matters, you should specify it yourself.

        Parameters
        ----------
        **conditions : Any
            Field values the variant must have.

        Returns
        -------
        Variant | None
            The first variant matching the conditions, or `None` if no match is found.
        """
        ...


class _Variant(_Resource, Variant):
    @property
    def schedules(self) -> Schedules:
        warnings.warn(
            "The schedule API is experimental and may change in future releases.",
            FutureWarning,
            stacklevel=2,
        )
        return _Schedules(
            self._ctx,
            posixpath.join(self._path, "schedules"),
            app_id=self["app_id"],
            variant_id=self["id"],
        )

    def render(self) -> Task:
        response = self._ctx.client.post(posixpath.join(self._path, "render"))
        return _task_from_response(self._ctx, response.json())

    def send_mail(
        self, to: Literal["me", "collaborators", "collaborators_viewers"] = "me"
    ) -> None:
        warnings.warn(
            "send_mail() is experimental and may change in future releases.",
            FutureWarning,
            stacklevel=2,
        )
        params = {
            "email": to,
            "rendering_id": self["rendering_id"],
        }
        self._ctx.client.post(posixpath.join(self._path, "sender"), params=params)


class _Variants(_ResourceSequence, Variants):
    _resource_class = _Variant

    def __init__(self, ctx: Context, path: str) -> None:
        super().__init__(ctx, path, uid="id")

    def _to_resource(self, result: dict) -> _Variant:
        path = posixpath.join(_VARIANTS_PATH, str(result[self._uid]))
        return _Variant(self._ctx, path, **result)

    def fetch(self) -> Iterable[Variant]:  # pyright: ignore[reportIncompatibleMethodOverride]
        response = self._ctx.client.get(self._path)
        return [self._to_resource(result) for result in response.json() or []]

    def find(self, uid: int | str, /) -> Variant:  # pyright: ignore[reportIncompatibleMethodOverride]
        response = self._ctx.client.get(posixpath.join(_VARIANTS_PATH, str(uid)))
        return self._to_resource(response.json())

    def find_by(self, **conditions: Any) -> Variant | None:
        # The listing takes no filters, so conditions are matched here and not sent.
        return next((v for v in self.fetch() if v.items() >= conditions.items()), None)
