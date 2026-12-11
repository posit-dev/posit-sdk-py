"""Tag resources."""

from __future__ import annotations

import posixpath
from abc import abstractmethod

from typing_extensions import (
    TYPE_CHECKING,
    Any,
    Iterable,
    Iterator,
    List,
    Protocol,
    Sequence,
    TypeVar,
    overload,
    runtime_checkable,
)

from .resources import Resource, ResourceSequence, _Destroyable, _ResourceSequence

if TYPE_CHECKING:
    from .content import ContentItem
    from .context import Context

T = TypeVar("T", bound=Resource)


class Tag(Resource, Protocol):
    """A tag.

    Tags form a tree. A tag without a parent is a top-level tag, which Connect treats as a
    category.
    """

    @property
    def parent(self) -> Tag | None:
        """The parent of this tag.

        Returns
        -------
        Tag | None
            The parent tag, or `None` if this is a top-level tag.

        Examples
        --------
        ```python
        import posit

        client = posit.connect.Client()
        mytag = client.tags.find("TAG_ID_HERE")

        parent = mytag.parent
        ```
        """
        ...

    @property
    def children(self) -> ResourceSequence[Tag]:
        """The tags that are direct children of this tag.

        Returns
        -------
        ResourceSequence[Tag]
            The child tags. (Does not include this tag.)

        Examples
        --------
        ```python
        import posit

        client = posit.connect.Client()
        mytag = client.tags.find("TAG_ID_HERE")

        for child in mytag.children:
            print(child["name"])
        ```
        """
        ...

    @property
    def descendants(self) -> ResourceSequence[Tag]:
        """The tags that descend from this tag: its children, their children, and so on.

        Returns
        -------
        ResourceSequence[Tag]
            The descendant tags. (Does not include this tag.)

        Examples
        --------
        ```python
        import posit

        client = posit.connect.Client()
        mytag = client.tags.find("TAG_ID_HERE")

        descendant_count = len(mytag.descendants)
        ```
        """
        ...

    @property
    def content(self) -> ResourceSequence[ContentItem]:
        """The content items that are tagged with this tag.

        Returns
        -------
        ResourceSequence[ContentItem]
            The content items tagged with this tag.

        Examples
        --------
        ```python
        import posit

        client = posit.connect.Client()
        first_tag = client.tags[0]

        for content_item in first_tag.content:
            print(content_item["name"])
        ```
        """
        ...

    def destroy(self) -> None:
        """Destroy the tag.

        Destroys the tag and all of its descendants.

        Warnings
        --------
        This operation is irreversible.

        Examples
        --------
        ```python
        import posit

        client = posit.connect.Client()
        first_tag = client.tags[0]

        first_tag.destroy()
        ```
        """
        ...

    @overload
    def update(self, /, *, name: str = ..., parent: Tag | None = ...) -> None: ...
    @overload
    def update(self, /, *, name: str = ..., parent_id: str | None = ...) -> None: ...

    def update(self, **attributes: Any) -> None:
        """Update the tag.

        Parameters
        ----------
        name : str
            The name of the tag.
        parent : Tag | None, optional
            The parent `Tag` object. If there is no parent, the tag is a top-level tag. To remove
            the parent tag, set the value to `None`. Only one of `parent` or `parent_id` can be
            provided.
        parent_id : str | None, optional
            The identifier for the parent tag. If there is no parent, the tag is a top-level tag.
            To remove the parent tag, set the value to `None`.

        Examples
        --------
        ```python
        import posit

        client = posit.connect.Client()
        last_tag = client.tags[-1]

        # Update the tag's name
        last_tag.update(name="new_name")

        # Update the tag's parent
        parent_tag = client.tags[0]
        last_tag.update(parent=parent_tag)
        last_tag.update(parent_id=parent_tag["id"])
        ```
        """
        ...


@runtime_checkable
class Tags(ResourceSequence[Tag], Protocol):
    """The tags on a Connect server."""

    @overload
    def create(self, /, *, name: str) -> Tag: ...
    @overload
    def create(self, /, *, name: str, parent: Tag) -> Tag: ...
    @overload
    def create(self, /, *, name: str, parent_id: str) -> Tag: ...

    def create(self, **attributes: Any) -> Tag:
        """Create a tag.

        Parameters
        ----------
        name : str
            The name of the tag.
        parent : Tag, optional
            The parent `Tag` object. If there is no parent, the tag is a top-level tag. Only one of
            `parent` or `parent_id` can be provided.
        parent_id : str, optional
            The identifier for the parent tag. If there is no parent, the tag is a top-level tag.

        Returns
        -------
        Tag
            The created tag.

        Examples
        --------
        ```python
        import posit

        client = posit.connect.Client()

        category_tag = client.tags.create(name="category_name")
        tag = client.tags.create(name="tag_name", parent=category_tag)
        ```
        """
        ...

    @overload
    def fetch(self, /, *, name: str = ..., parent: Tag = ...) -> Iterable[Tag]: ...
    @overload
    def fetch(self, /, *, name: str = ..., parent_id: str = ...) -> Iterable[Tag]: ...

    def fetch(self, **conditions: Any) -> Iterable[Tag]:
        """Fetch tags, optionally narrowed by name and/or parent.

        Note: tag names are only unique within the scope of a parent, which means that it is
        possible to have multiple results when querying by name; However, querying by both `name`
        and `parent` ensures a single result.

        Parameters
        ----------
        name : str, optional
            The name of the tag.
        parent : Tag, optional
            The parent `Tag` object. Only one of `parent` or `parent_id` can be provided.
        parent_id : str, optional
            The identifier for the parent tag.

        Returns
        -------
        Iterable[Tag]
            The tags that match. Defaults to all tags.

        Examples
        --------
        ```python
        import posit

        client = posit.connect.Client()

        # All tags
        all_tags = client.tags.fetch()

        # All tags with the name
        named_tags = list(client.tags.fetch(name="tag_name"))

        # All tags with the name and parent
        subtags = client.tags.fetch(name="sub_name", parent=named_tags[0])
        subtags = client.tags.fetch(name="sub_name", parent_id=named_tags[0]["id"])
        ```
        """
        ...

    def find(self, uid: str, /) -> Tag:
        """Find a tag by its identifier.

        Parameters
        ----------
        uid : str
            The identifier for the tag.

        Returns
        -------
        Tag

        Examples
        --------
        ```python
        import posit

        client = posit.connect.Client()
        mytag = client.tags.find("TAG_ID_HERE")
        ```
        """
        ...

    @overload
    def find_by(self, /, *, name: str = ..., parent: Tag = ...) -> Tag | None: ...
    @overload
    def find_by(self, /, *, name: str = ..., parent_id: str = ...) -> Tag | None: ...

    def find_by(self, **conditions: Any) -> Tag | None:
        """Find the first tag matching the specified conditions.

        There is no implied ordering, so if order matters, you should specify it yourself.

        Parameters
        ----------
        name : str, optional
            The name of the tag.
        parent : Tag, optional
            The parent `Tag` object. Only one of `parent` or `parent_id` can be provided.
        parent_id : str, optional
            The identifier for the parent tag.

        Returns
        -------
        Tag | None
            The first tag matching the conditions, or `None` if no match is found.

        Examples
        --------
        ```python
        import posit

        client = posit.connect.Client()
        category_tag = client.tags.find_by(name="category_name")
        tag = client.tags.find_by(name="tag_name", parent=category_tag)
        ```
        """
        ...


@runtime_checkable
class ContentItemTags(ResourceSequence[Tag], Protocol):
    """The tags of a content item."""

    def fetch(self) -> Iterable[Tag]:
        """Fetch all tags of the content item.

        Returns
        -------
        Iterable[Tag]
        """
        ...

    def add(self, tag: str | Tag) -> None:
        """Add the specified tag to the content item.

        When adding a tag, all tags above the specified tag in the tag tree are also added to the
        content item.

        Parameters
        ----------
        tag : str | Tag
            The tag id or tag object to add to the content item.

        Examples
        --------
        ```python
        import posit

        client = posit.connect.Client()

        content_item = client.content.find_one()
        tag = client.tags[0]

        content_item.tags.add(tag)
        ```
        """
        ...

    def remove(self, tag: str | Tag) -> None:
        """Remove the specified tag from the content item.

        The tag itself is not destroyed. When removing a tag, all tags above the specified tag in
        the tag tree are also removed from the content item.

        Parameters
        ----------
        tag : str | Tag
            The tag id or tag object to remove from the content item.

        Examples
        --------
        ```python
        import posit

        client = posit.connect.Client()

        content_item = client.content.find_one()
        content_item_first_tag = content_item.tags[0]

        content_item.tags.remove(content_item_first_tag)
        ```
        """
        ...


def _resolve_parent(kwargs: dict) -> dict:
    """Replace `parent=` (a tag) with `parent_id=`, rejecting both together."""
    parent = kwargs.get("parent", None)
    parent_id = kwargs.get("parent_id", None)
    if parent is None:
        return kwargs
    if parent and parent_id:
        raise ValueError("Cannot provide both `parent=` and `parent_id=`")
    if not isinstance(parent, _Tag):
        raise TypeError(
            "`parent=` must be a Tag instance. If using a string, please use `parent_id=`"
        )

    resolved = {**kwargs}
    del resolved["parent"]
    resolved["parent_id"] = parent["id"]
    return resolved


class _Tag(_Destroyable, Tag):
    @property
    def _tags_path(self) -> str:
        return posixpath.dirname(self._path)

    @property
    def parent(self) -> Tag | None:
        parent_id = self.get("parent_id")
        if parent_id is None:
            return None
        return _Tags(self._ctx, self._tags_path, uid="id").find(parent_id)

    @property
    def children(self) -> ResourceSequence[Tag]:
        return _ChildTags(self._ctx, self._tags_path, parent_id=self["id"])

    @property
    def descendants(self) -> ResourceSequence[Tag]:
        return _DescendantTags(self._ctx, self._tags_path, ancestor_id=self["id"])

    @property
    def content(self) -> ResourceSequence[ContentItem]:
        return _TagContentItems(self._ctx, posixpath.join(self._path, "content"))

    def update(self, **attributes: Any) -> None:  # pyright: ignore[reportIncompatibleMethodOverride]
        response = self._ctx.client.patch(self._path, json=_resolve_parent(attributes))
        super().update(**response.json())


class _Tags(_ResourceSequence, Tags):
    _resource_class = _Tag

    def create(self, **attributes: Any) -> Tag:
        return super().create(**_resolve_parent(attributes))

    def fetch(self, **conditions: Any) -> Iterable[Tag]:
        return super().fetch(**_resolve_parent(conditions))

    def find(self, uid: str, /) -> Tag:  # pyright: ignore[reportIncompatibleMethodOverride]
        # An empty identifier would resolve to the path of the sequence itself.
        if not isinstance(uid, str):
            raise TypeError("`uid` must be a string")
        if uid == "":
            raise ValueError("`uid` cannot be an empty string")
        return super().find(uid)

    def find_by(self, **conditions: Any) -> Tag | None:
        return super().find_by(**_resolve_parent(conditions))


class _ReadOnlyTagSequence(Sequence[T], ResourceSequence[T]):
    """A sequence that is only read.

    The shared sequence base always carries `create`, `find` and `find_by`, which on these
    sequences would send requests Connect does not have, or create a tag in the wrong place.
    """

    def __init__(self, ctx: Context, path: str) -> None:
        self._ctx = ctx
        self._path = path
        self._fetched: List[T] | None = None

    @abstractmethod
    def _fetch(self) -> List[T]: ...

    def _resources(self) -> List[T]:
        if self._fetched is None:
            self._fetched = self._fetch()
        return self._fetched

    def __getitem__(self, index):
        return self._resources()[index]

    def __len__(self) -> int:
        return len(self._resources())

    def __iter__(self) -> Iterator[T]:
        return iter(self._resources())

    def __str__(self) -> str:
        return str(self._resources())

    def __repr__(self) -> str:
        return repr(self._resources())


class _ChildTags(_ReadOnlyTagSequence[Tag]):
    def __init__(self, ctx: Context, path: str, *, parent_id: str) -> None:
        super().__init__(ctx, path)
        self._parent_id = parent_id

    def _fetch(self) -> List[Tag]:
        return list(_Tags(self._ctx, self._path, uid="id").fetch(parent_id=self._parent_id))


class _DescendantTags(_ReadOnlyTagSequence[Tag]):
    def __init__(self, ctx: Context, path: str, *, ancestor_id: str) -> None:
        super().__init__(ctx, path)
        self._ancestor_id = ancestor_id

    def _fetch(self) -> List[Tag]:
        # Asking Connect for the children of each tag in turn would cost a request per
        # descendant. Connect returns every tag in one request, so walk the tree locally.
        all_tags = _Tags(self._ctx, self._path, uid="id").fetch()
        remaining: List[Tag] = [tag for tag in all_tags if tag.get("parent_id")]
        descendants: List[Tag] = []
        ancestor_ids = {self._ancestor_id}
        found = True
        # Repeat until a pass finds nothing, because a tag may be listed before its parent.
        while found:
            found = False
            for tag in [*remaining]:
                if tag["parent_id"] in ancestor_ids:
                    descendants.append(tag)
                    ancestor_ids.add(tag["id"])
                    remaining.remove(tag)
                    found = True
        return descendants


class _TagContentItems(_ReadOnlyTagSequence["ContentItem"]):
    def _fetch(self) -> List[ContentItem]:
        from .content import _to_content_item

        response = self._ctx.client.get(self._path)
        return [_to_content_item(self._ctx, result) for result in response.json()]


def _to_tag_id(tag: str | Tag) -> str:
    if isinstance(tag, _Tag):
        tag_id = tag["id"]
        if not isinstance(tag_id, str):
            raise TypeError(f'Expected `tag=` `"id"` to be a string. Received: {tag}')
    elif isinstance(tag, str):
        tag_id = tag
    else:
        raise TypeError(f"Expected `tag=` to be a string or Tag object. Received: {tag}")

    if tag_id == "":
        raise ValueError(f"Expected 'tag=' ID to be non-empty. Received: {tag_id}")

    return tag_id


class _ContentItemTags(_ReadOnlyTagSequence[Tag], ContentItemTags):
    def __init__(self, ctx: Context, path: str, *, tags_path: str) -> None:
        super().__init__(ctx, path)
        self._tags_path = tags_path

    def fetch(self) -> Iterable[Tag]:
        return self._fetch()

    def _fetch(self) -> List[Tag]:
        response = self._ctx.client.get(self._path)
        # A tag is addressed under the server's tags, not under the content item.
        return [
            _Tag(self._ctx, posixpath.join(self._tags_path, str(result["id"])), **result)
            for result in response.json()
        ]

    def add(self, tag: str | Tag) -> None:
        self._ctx.client.post(self._path, json={"tag_id": _to_tag_id(tag)})

    def remove(self, tag: str | Tag) -> None:
        self._ctx.client.delete(posixpath.join(self._path, _to_tag_id(tag)))
