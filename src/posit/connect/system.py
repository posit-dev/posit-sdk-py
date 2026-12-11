"""System resources."""

from __future__ import annotations

import posixpath

from typing_extensions import (
    TYPE_CHECKING,
    Any,
    Iterable,
    Literal,
    Protocol,
    overload,
    runtime_checkable,
)

from .resources import Resource, ResourceSequence, _Resource, _ResourceSequence

if TYPE_CHECKING:
    from .context import Context
    from .tasks import Task


class SystemRuntimeCache(Resource, Protocol):
    """A content runtime package cache.

    Its fields are `language` (for example `"Python"`), `version` (for example `"3.8.12"`)
    and `image_name`, the name of the cache's execution environment (for example `"Local"`).
    """

    @overload
    def destroy(self, *, dry_run: Literal[True]) -> None: ...
    @overload
    def destroy(self, *, dry_run: Literal[False] = False) -> Task: ...
    def destroy(self, *, dry_run: bool = False) -> Task | None:
        """
        Destroy a content runtime package cache.

        This action is only available to administrators.

        Parameters
        ----------
        dry_run : bool, optional
            If `True`, the cache will not be destroyed, only the operation will be simulated.

        Returns
        -------
        Task | None
            The task object if the operation was successful. If `dry_run=True`, `None` is returned.

        Examples
        --------
        ```python
        from posit.connect import Client

        client = Client()

        first_runtime_cache = client.system.caches.runtime[0]

        # Destroy the cache
        task = first_runtime_cache.destroy(dry_run=False)

        # Wait for the task to finish
        task.wait_for()
        ```
        """
        ...


@runtime_checkable
class SystemRuntimeCaches(ResourceSequence[SystemRuntimeCache], Protocol):
    """
    System runtime caches.

    The content runtime caches on a server. These include packrat and Python
    environment caches.

    This information is available only to administrators.
    """

    def fetch(self) -> Iterable[SystemRuntimeCache]:
        """
        Fetch all content runtime caches.

        These include packrat and Python environment caches.

        This information is available only to administrators.

        Returns
        -------
        Iterable[SystemRuntimeCache]

        Examples
        --------
        ```python
        from posit.connect import Client

        client = Client()

        for runtime_cache in client.system.caches.runtime:
            print(runtime_cache["language"], runtime_cache["version"])
        ```
        """
        ...

    def find_by(self, **conditions: Any) -> SystemRuntimeCache | None:
        """Find the first runtime cache matching the specified conditions.

        There is no implied ordering, so if order matters, you should specify it yourself.

        Parameters
        ----------
        **conditions : Any
            Field values the runtime cache must have: `language`, `version` or `image_name`.

        Returns
        -------
        SystemRuntimeCache | None
            The first runtime cache matching the conditions, or `None` if no match is found.

        Examples
        --------
        ```python
        cache = client.system.caches.runtime.find_by(language="Python", version="3.12.5")
        ```
        """
        ...

    @overload
    def destroy(
        self,
        /,
        *,
        language: str,
        version: str,
        image_name: str,
        dry_run: Literal[True],
    ) -> None: ...

    @overload
    def destroy(
        self,
        /,
        *,
        language: str,
        version: str,
        image_name: str,
        dry_run: Literal[False] = False,
    ) -> Task: ...

    def destroy(
        self,
        /,
        *,
        language: str,
        version: str,
        image_name: str,
        dry_run: bool = False,
    ) -> Task | None:
        """
        Destroy a content runtime package cache.

        Destroy a content runtime package cache by specifying language, version, and execution
        environment.

        This action is only available to administrators.

        Parameters
        ----------
        language : str
            The runtime language of the cache.
        version : str
            The language version of the cache.
        image_name : str
            The name of the cache's execution environment.
        dry_run : bool, optional
            If `True`, the cache will not be destroyed, only the operation will be simulated.

        Returns
        -------
        Task | None
            The task object if the operation was successful. If `dry_run=True`, `None` is returned.

        Examples
        --------
        ```python
        from posit.connect import Client

        client = Client()

        first_runtime_cache = client.system.caches.runtime[0]

        # Destroy the cache
        task = first_runtime_cache.destroy(dry_run=False)

        # Or, destroy the cache by specifying the cache's fields
        task = client.system.caches.runtime.destroy(
            language="Python",
            version="3.12.5",
            image_name="Local",
            dry_run=False,
        )
        ```
        """
        ...


class SystemCaches(Protocol):
    """System caches."""

    @property
    def runtime(self) -> SystemRuntimeCaches:
        """
        System runtime caches.

        Returns
        -------
        SystemRuntimeCaches
            The content runtime caches on the server.

        Examples
        --------
        ```python
        from posit.connect import Client

        client = Client()

        caches = client.system.caches.runtime
        ```
        """
        ...


class System(Protocol):
    """System information."""

    @property
    def caches(self) -> SystemCaches:
        """
        The system caches.

        Returns
        -------
        SystemCaches
            The caches on the server, by kind.

        Examples
        --------
        ```python
        from posit.connect import Client

        client = Client()

        caches = client.system.caches.runtime
        ```
        """
        ...


class _SystemRuntimeCache(_Resource, SystemRuntimeCache):
    def destroy(self, **kwargs) -> Task | None:  # pyright: ignore[reportIncompatibleMethodOverride]
        body = {**self, **kwargs}
        response = self._ctx.client.delete(self._path, json=body)

        task_id = response.json().get("task_id")
        if not task_id:
            return None
        return self._ctx.client.tasks.find(task_id)


class _SystemRuntimeCaches(_ResourceSequence, SystemRuntimeCaches):
    _resource_class = _SystemRuntimeCache

    # A runtime cache has no identifier or path of its own; it is destroyed through
    # the sequence's path, with its fields as the request body.
    def _to_resource(self, result: dict) -> _SystemRuntimeCache:
        return _SystemRuntimeCache(self._ctx, self._path, **result)

    def fetch(self) -> Iterable[SystemRuntimeCache]:  # pyright: ignore[reportIncompatibleMethodOverride]
        response = self._ctx.client.get(self._path)
        return [self._to_resource(result) for result in response.json()["caches"]]

    def find_by(self, **conditions: Any) -> SystemRuntimeCache | None:
        # Connect cannot narrow runtime caches, so the conditions are matched here only.
        return next((v for v in self.fetch() if v.items() >= conditions.items()), None)

    def find(self, *_args, **_kwargs):  # pyright: ignore[reportIncompatibleMethodOverride]
        # Without this, the 0.x `find()` would fall through to the shared `find` and
        # return the whole listing wrapped as one runtime cache.
        raise AttributeError(
            "'SystemRuntimeCaches' object has no attribute 'find'. "
            "Read the sequence directly or use 'fetch' instead."
        )

    def create(self, *_args, **_kwargs):  # pyright: ignore[reportIncompatibleMethodOverride]
        # Connect has no endpoint that creates a runtime cache.
        raise AttributeError("'SystemRuntimeCaches' object has no attribute 'create'.")

    def destroy(self, /, **kwargs) -> Task | None:  # pyright: ignore[reportIncompatibleMethodOverride]
        dry_run: bool | None = kwargs.pop("dry_run", None)
        runtime_cache = self._to_resource(kwargs)

        dry_run_args = {} if dry_run is None else {"dry_run": dry_run}
        return runtime_cache.destroy(**dry_run_args)


class _SystemCaches(SystemCaches):
    def __init__(self, ctx: Context, path: str) -> None:
        self._ctx = ctx
        self._path = path

    @property
    def runtime(self) -> SystemRuntimeCaches:
        return _SystemRuntimeCaches(self._ctx, posixpath.join(self._path, "runtime"))


class _System(System):
    def __init__(self, ctx: Context, path: str) -> None:
        self._ctx = ctx
        self._path = path

    @property
    def caches(self) -> SystemCaches:
        return _SystemCaches(self._ctx, posixpath.join(self._path, "caches"))
