from __future__ import annotations

import operator
import posixpath
import re
import warnings
from abc import ABC

from typing_extensions import (
    TYPE_CHECKING,
    Any,
    Dict,
    ItemsView,
    Iterable,
    Iterator,
    KeysView,
    List,
    Protocol,
    Sequence,
    SupportsIndex,
    TypeVar,
    ValuesView,
    overload,
)

from .context import Context
from .cursors import CursorPaginator
from .paginator import Paginator

if TYPE_CHECKING:
    from .context import Context


class BaseResource(dict):
    def __init__(self, ctx: Context, /, **kwargs):
        super().__init__(**kwargs)
        self._ctx = ctx

    def __getattr__(self, name):
        if name in self:
            warnings.warn(
                f"Accessing the field '{name}' via attribute is deprecated and will be removed in v1.0.0. "
                f"Please use __getitem__ (e.g., {self.__class__.__name__.lower()}['{name}']) for field access instead.",
                DeprecationWarning,
                stacklevel=2,
            )
            return self[name]
        raise AttributeError(f"'{self.__class__.__name__}' object has no attribute '{name}'")

    def update(self, *args, **kwargs):
        super().update(*args, **kwargs)


class Resources:
    def __init__(self, ctx: Context) -> None:
        self._ctx = ctx


class Active(ABC, BaseResource):
    def __init__(self, ctx: Context, path: str, /, **attributes):
        """A dict abstraction for any HTTP endpoint that returns a singular resource.

        Extends the `Resource` class and provides additional functionality for via the session context and an optional parent resource.

        Parameters
        ----------
        ctx : Context
            The context object containing the session and URL for API interactions.
        path : str
            The HTTP path component for the resource endpoint
        **attributes : dict
            Resource attributes passed
        """
        super().__init__(ctx, **attributes)
        self._ctx = ctx
        self._path = path


class Resource(Protocol):
    """A single thing stored by Connect, read as a mapping of its fields."""

    _ctx: Context
    _path: str

    def __getitem__(self, key: str, /) -> Any: ...

    def __iter__(self) -> Iterator[str]: ...

    def __len__(self) -> int: ...

    def __contains__(self, key: object, /) -> bool: ...

    @overload
    def get(self, key: str, /) -> Any | None: ...

    @overload
    def get(self, key: str, default: Any, /) -> Any: ...

    def keys(self) -> KeysView[str]: ...

    def values(self) -> ValuesView[Any]: ...

    def items(self) -> ItemsView[str, Any]: ...


class _Resource(Dict[str, Any], Resource):
    # Positional-only so a field may be called `ctx` or `path`, as a visit's is.
    def __init__(self, ctx: Context, path: str, /, **attributes):
        self._ctx = ctx
        self._path = path
        super().__init__(**attributes)


class _Destroyable(_Resource):
    """Opt-in for resources whose public type declares `destroy`."""

    def destroy(self) -> None:
        self._ctx.client.delete(self._path)


class _Updatable(_Resource):
    """Opt-in for resources whose public type declares `update`."""

    def update(self, **attributes):  # pyright: ignore[reportIncompatibleMethodOverride]
        response = self._ctx.client.put(self._path, json=attributes)
        result = response.json()
        super().update(**result)


T = TypeVar("T", bound=Resource)


def _prefix_needed_by(index: slice) -> int | None:
    """How many leading resources a slice needs, or None when that depends on the length."""
    forwards = index.step is None or index.step > 0
    no_negative_bounds = (index.start or 0) >= 0 and index.stop is not None and index.stop >= 0
    return index.stop if forwards and no_negative_bounds else None


def _resources_in_pages(sequence: _ResourceSequence, paginator: Paginator | CursorPaginator):
    for page in paginator.fetch_pages():
        for result in page.results:
            yield sequence._to_resource(result)


class ResourceSequence(Protocol[T]):
    @overload
    def __getitem__(self, index: SupportsIndex, /) -> T: ...

    @overload
    def __getitem__(self, index: slice, /) -> List[T]: ...

    def __len__(self) -> int: ...

    def __iter__(self) -> Iterator[T]: ...

    def __str__(self) -> str: ...

    def __repr__(self) -> str: ...


class _ResourceSequence(Sequence[T], ResourceSequence[T]):
    _resource_class: type[_Resource] = _Resource

    def __init__(self, ctx: Context, path: str, *, uid: str = "guid"):
        self._ctx = ctx
        self._path = path
        self._uid = uid
        self._fetched: List[Any] = []
        self._unfetched: Iterator[Any] | None = None

    def _resources(self, count: int | None = None) -> List[Any]:
        """Return the resources read so far, first reading on until there are `count` of them.

        Fetch once per sequence; accessors hand out a new sequence on every access. A
        paginated `fetch` is consumed only as far as needed, so each page is requested at
        most once and only when something reads that far. With no `count`, read everything.
        """
        if self._unfetched is None:
            self._unfetched = iter(self.fetch())
        try:
            while count is None or len(self._fetched) < count:
                self._fetched.append(next(self._unfetched))
        except StopIteration:
            pass
        except BaseException:
            # A failed generator cannot resume, and would otherwise look like the end.
            self._fetched = []
            self._unfetched = None
            raise
        return self._fetched

    def _to_resource(self, result: dict) -> Any:
        path = posixpath.join(self._path, str(result[self._uid]))
        return self._resource_class(self._ctx, path, **result)

    def __getitem__(self, index: Any) -> Any:
        if isinstance(index, slice):
            return self._resources(_prefix_needed_by(index))[index]
        position = operator.index(index)
        return self._resources(position + 1 if position >= 0 else None)[position]

    def __len__(self) -> int:
        return len(self._resources())

    def __bool__(self) -> bool:
        # Without this, truthiness falls back to `len` and reads every page.
        return len(self._resources(1)) > 0

    def __iter__(self) -> Iterator[T]:
        position = 0
        while position < len(self._resources(position + 1)):
            yield self._fetched[position]
            position += 1

    def __str__(self) -> str:
        return str(self._resources())

    def __repr__(self) -> str:
        return repr(self._resources())

    def create(self, **attributes: Any) -> Any:
        response = self._ctx.client.post(self._path, json=attributes)
        return self._to_resource(response.json())

    def fetch(self, **conditions) -> Iterable[Any]:
        response = self._ctx.client.get(self._path, params=conditions)
        return [self._to_resource(result) for result in response.json()]

    def find(self, *args: str) -> Any:
        path = posixpath.join(self._path, *args)
        response = self._ctx.client.get(path)
        return self._resource_class(self._ctx, path, **response.json())

    def find_by(self, **conditions) -> Any | None:
        """
        Find the first record matching the specified conditions.

        There is no implied ordering, so if order matters, you should specify it yourself.

        Parameters
        ----------
        **conditions : Any

        Returns
        -------
        Optional[T]
            The first record matching the conditions, or `None` if no match is found.
        """
        collection = self.fetch(**conditions)
        return next((v for v in collection if v.items() >= conditions.items()), None)


class _PaginatedResourceSequence(_ResourceSequence):
    def __init__(self, ctx, path: str, *, uid: str = "guid", page_size: int | None = None):
        super().__init__(ctx, path, uid=uid)
        self._page_size = page_size

    def fetch(self, **conditions):
        paginator = Paginator(self._ctx, self._path, dict(**conditions), page_size=self._page_size)
        return _resources_in_pages(self, paginator)


class _CursorPaginatedResourceSequence(_ResourceSequence):
    """A sequence Connect pages by cursor, whose resources have no identifier of their own."""

    def _to_resource(self, result: dict) -> Any:
        return self._resource_class(self._ctx, self._path, **result)

    def fetch(self, **conditions):
        return _resources_in_pages(
            self, CursorPaginator(self._ctx, self._path, dict(**conditions))
        )


def _matches_exact(item: BaseResource, key: str, value: str):
    item_value = item.get(key)
    if item_value is None or not isinstance(item_value, str):
        return False
    return item_value == value


def _matches_pattern(item: BaseResource, key: str, pattern: str):
    item_value = item.get(key)
    if item_value is None or not isinstance(item_value, str):
        return False
    return re.search(pattern, item_value) is not None


def _contains_dict_key_values(item: BaseResource, key: str, value: dict):
    item_value = item.get(key)
    if item_value is None or not isinstance(item_value, dict):
        return False
    return all(item_value.get(k) == v for k, v in value.items())
