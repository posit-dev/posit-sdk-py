"""Group resources."""

from __future__ import annotations

import posixpath

from typing_extensions import (
    TYPE_CHECKING,
    Any,
    Iterable,
    Iterator,
    List,
    NotRequired,
    Optional,
    Protocol,
    Required,
    Sequence,
    TypedDict,
    Unpack,
    overload,
    runtime_checkable,
)

from .paginator import Paginator
from .resources import Resource, ResourceSequence, _Destroyable, _PaginatedResourceSequence
from .users import User, _User, _Users

if TYPE_CHECKING:
    from .context import Context

# The conditions Connect itself filters groups by. Any other condition names a field.
_FILTERS = frozenset({"prefix"})


class _CreateGroup(TypedDict):
    name: Required[str]
    unique_id: NotRequired[Optional[str]]


class _FetchGroups(TypedDict):
    prefix: NotRequired[str]


class Group(Resource, Protocol):
    """A group of users on the Connect server."""

    @property
    def members(self) -> GroupMembers:
        """The users in the group.

        Returns
        -------
        GroupMembers
            All the users in the group.

        Examples
        --------
        ```python
        from posit.connect import Client

        client = Client("https://posit.example.com", "API_KEY")

        group = client.groups.find("GROUP_GUID_HERE")
        for user in group.members:
            print(user["username"])

        # Get count of group members
        group_user_count = len(group.members)
        ```
        """
        ...

    def destroy(self) -> None:
        """Destroy the group.

        Warnings
        --------
        This operation is irreversible.

        Examples
        --------
        ```python
        from posit.connect import Client

        client = Client("https://posit.example.com", "API_KEY")

        group = client.groups.find("GROUP_GUID_HERE")

        # Destroy the group
        group.destroy()
        ```

        See Also
        --------
        * https://docs.posit.co/connect/api/#delete-/v1/groups/-guid-
        """
        ...


@runtime_checkable
class GroupMembers(ResourceSequence[User], Protocol):
    """The users in a group."""

    def fetch(self) -> Iterable[User]:
        """Fetch the users in the group.

        Returns
        -------
        Iterable[User]
            All the users in the group.

        Examples
        --------
        ```python
        from posit.connect import Client

        client = Client("https://posit.example.com", "API_KEY")

        group = client.groups.find("GROUP_GUID_HERE")

        # Fetch all users in the group
        group_users = list(group.members.fetch())
        ```

        See Also
        --------
        * https://docs.posit.co/connect/api/#get-/v1/groups/-group_guid-/members
        """
        ...

    @overload
    def add(self, user: User, /) -> None: ...
    @overload
    def add(self, /, *, user_guid: str) -> None: ...

    def add(self, user: Optional[User] = None, /, *, user_guid: Optional[str] = None) -> None:
        """Add a user to the group.

        Parameters
        ----------
        user : User
            User object to add to the group. Only one of `user=` or `user_guid=` can be provided.
        user_guid : str
            The user GUID.

        Examples
        --------
        ```python
        from posit.connect import Client

        client = Client("https://posit.example.com", "API_KEY")

        group = client.groups.find("GROUP_GUID_HERE")
        user = client.users.find("USER_GUID_HERE")

        # Add a user to the group
        group.members.add(user)

        # Add multiple users to the group
        for user in client.users:
            group.members.add(user)

        # Add a user to the group by GUID
        group.members.add(user_guid="USER_GUID_HERE")
        ```

        See Also
        --------
        * https://docs.posit.co/connect/api/#post-/v1/groups/-group_guid-/members
        """
        ...

    @overload
    def remove(self, user: User, /) -> None: ...
    @overload
    def remove(self, /, *, user_guid: str) -> None: ...

    def remove(self, user: Optional[User] = None, /, *, user_guid: Optional[str] = None) -> None:
        """Remove a user from the group.

        The user is not destroyed.

        Parameters
        ----------
        user : User
            User object to remove from the group. Only one of `user=` or `user_guid=` can be
            provided.
        user_guid : str
            The user GUID.

        Examples
        --------
        ```python
        from posit.connect import Client

        client = Client("https://posit.example.com", "API_KEY")

        group = client.groups.find("GROUP_GUID_HERE")

        # Remove a user from the group
        first_user = group.members[0]
        group.members.remove(first_user)

        # Remove multiple users from the group
        for group_user in group.members[:2]:
            group.members.remove(group_user)

        # Remove a user from the group by GUID
        group.members.remove(user_guid="USER_GUID_HERE")
        ```

        See Also
        --------
        * https://docs.posit.co/connect/api/#delete-/v1/groups/-group_guid-/members/-user_guid-
        """
        ...


@runtime_checkable
class Groups(ResourceSequence[Group], Protocol):
    """The groups on the Connect server."""

    def create(self, **attributes: Unpack[_CreateGroup]) -> Group:
        """Create a group.

        Parameters
        ----------
        name : str, required
            The name of the group.
        unique_id : str | None, not required
            The identifier of the group in the authentication provider, where one is used.

        Returns
        -------
        Group
            The newly created group.

        Examples
        --------
        >>> group = client.groups.create(name="Friends")

        See Also
        --------
        * https://docs.posit.co/connect/api/#post-/v1/groups
        """
        ...

    def fetch(self, **conditions: Unpack[_FetchGroups]) -> Iterable[Group]:
        """Fetch the groups matching the specified conditions.

        Groups are read from Connect a page at a time, as the result is iterated.

        Parameters
        ----------
        prefix : str, not required
            Filter by group name prefix. Casing is ignored.

        Returns
        -------
        Iterable[Group]
            The groups matching the specified conditions.

        Examples
        --------
        >>> groups = client.groups.fetch(prefix="fri")

        See Also
        --------
        * https://docs.posit.co/connect/api/#get-/v1/groups
        """
        ...

    def find(self, uid: str, /) -> Group:
        """Find a group by its unique identifier (guid).

        Parameters
        ----------
        uid : str
            The unique identifier (guid) of the group to retrieve.

        Returns
        -------
        Group

        Examples
        --------
        >>> group = client.groups.find("6f300623-1e0c-48e6-a473-ddf630c0c0c3")

        See Also
        --------
        * https://docs.posit.co/connect/api/#get-/v1/groups/-guid-
        """
        ...

    def find_by(self, **conditions: Any) -> Group | None:
        """Find the first group matching the specified conditions.

        There is no implied ordering, so if order matters, you should specify it yourself.

        Parameters
        ----------
        prefix : str, not required
            Filter by group name prefix. Casing is ignored.
        **conditions : Any
            Field values the group must have, such as `name`. Connect does not filter by
            these, so groups are read a page at a time until one matches.

        Returns
        -------
        Group | None
            The first group matching the specified conditions, or `None` if no group is found.

        Examples
        --------
        Find a group with a name starting with 'fri':

        >>> group = client.groups.find_by(prefix="fri")

        Find the group with an exact name:

        >>> group = client.groups.find_by(prefix="Friends", name="Friends")

        See Also
        --------
        * https://docs.posit.co/connect/api/#get-/v1/groups
        """
        ...


class _Group(_Destroyable, Group):
    @property
    def members(self) -> GroupMembers:
        return _GroupMembers(self._ctx, posixpath.join(self._path, "members"))


class _Groups(_PaginatedResourceSequence, Groups):
    _resource_class = _Group

    def find_by(self, **conditions: Any) -> Group | None:
        filters = {key: value for key, value in conditions.items() if key in _FILTERS}
        fields = {key: value for key, value in conditions.items() if key not in _FILTERS}
        return next(
            (group for group in self.fetch(**filters) if group.items() >= fields.items()),
            None,
        )


def _to_user_guid(user: Optional[User], user_guid: Optional[str]) -> str:
    if user is not None:
        if user_guid:
            raise ValueError("Only one of `user=` or `user_guid=` should be provided.")
        if not isinstance(user, _User):
            raise TypeError(f"`user=` is not a `User` object. Received {user}")
        user_guid = user["guid"]

    if not isinstance(user_guid, str):
        raise TypeError(f"`user_guid=` should be a string. Received {user_guid}")
    if not user_guid:
        raise ValueError("`user_guid=` should not be empty.")
    return user_guid


class _GroupMembers(Sequence[User], GroupMembers):
    """The users in a group, which are added and removed but not created or found here.

    The shared sequence base always carries `create`, `find` and `find_by`, which here would
    send requests Connect does not have.
    """

    def __init__(self, ctx: Context, path: str) -> None:
        self._ctx = ctx
        self._path = path
        self._fetched: List[User] | None = None

    def _resources(self) -> List[User]:
        if self._fetched is None:
            self._fetched = list(self.fetch())
        return self._fetched

    def __getitem__(self, index):
        return self._resources()[index]

    def __len__(self) -> int:
        return len(self._resources())

    def __iter__(self) -> Iterator[User]:
        return iter(self._resources())

    def __str__(self) -> str:
        return str(self._resources())

    def __repr__(self) -> str:
        return repr(self._resources())

    def fetch(self) -> Iterable[User]:
        # A member is addressed under the server's users, not under the group.
        users = _Users(self._ctx, "v1/users")
        paginator = Paginator(self._ctx, self._path)
        return [users._to_resource(member) for member in paginator.fetch_results()]

    def add(self, user: Optional[User] = None, /, *, user_guid: Optional[str] = None) -> None:
        self._ctx.client.post(self._path, json={"user_guid": _to_user_guid(user, user_guid)})

    def remove(self, user: Optional[User] = None, /, *, user_guid: Optional[str] = None) -> None:
        self._ctx.client.delete(posixpath.join(self._path, _to_user_guid(user, user_guid)))
