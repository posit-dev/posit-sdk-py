"""User resources."""

from __future__ import annotations

import posixpath

from typing_extensions import (
    TYPE_CHECKING,
    Any,
    Iterable,
    Iterator,
    List,
    Literal,
    NotRequired,
    Protocol,
    Required,
    Sequence,
    TypedDict,
    Unpack,
    runtime_checkable,
)

from . import me
from .content import Content
from .resources import Resource, ResourceSequence, _PaginatedResourceSequence, _Updatable

if TYPE_CHECKING:
    from .context import Context
    from .groups import Group

# The conditions Connect itself filters users by. Any other condition names a field.
_FILTERS = frozenset({"prefix", "user_role", "account_status"})


class _CreateUser(TypedDict):
    username: Required[str]
    password: NotRequired[str]
    user_must_set_password: NotRequired[bool]
    email: NotRequired[str]
    first_name: NotRequired[str]
    last_name: NotRequired[str]
    user_role: NotRequired[Literal["administrator", "publisher", "viewer"]]
    unique_id: NotRequired[str]


class _UpdateUser(TypedDict):
    email: NotRequired[str]
    username: NotRequired[str]
    first_name: NotRequired[str]
    last_name: NotRequired[str]
    user_role: NotRequired[Literal["administrator", "publisher", "viewer"]]


class _FetchUsers(TypedDict):
    prefix: NotRequired[str]
    user_role: NotRequired[Literal["administrator", "publisher", "viewer"] | str]
    account_status: NotRequired[Literal["locked", "licensed", "inactive"] | str]


class User(Resource, Protocol):
    """A user of the Connect server."""

    @property
    def content(self) -> Content:
        """The content owned by the user.

        Returns
        -------
        Content
        """
        ...

    @property
    def groups(self) -> UserGroups:
        """The groups to which the user belongs.

        Returns
        -------
        UserGroups
            The groups of which the user is a member.

        Examples
        --------
        ```python
        user = client.users.find("USER_GUID_HERE")
        for group in user.groups:
            print(group["name"])
        ```
        """
        ...

    def lock(self, *, force: bool = False) -> None:
        """
        Lock the user account.

        You cannot unlock your own account unless you have administrative privileges. Once an account is locked, only an admin can unlock it.

        Parameters
        ----------
        force : bool, optional
            If `True`, overrides lock protection allowing a user to lock their own account. Default is `False`.

        Returns
        -------
        None

        Examples
        --------
        Lock another user's account:

        >>> user.lock()

        Attempt to lock your own account (will raise `RuntimeError` unless `force` is set to `True`):

        >>> user.lock(force=True)

        See Also
        --------
        * https://docs.posit.co/connect/api/#post-/v1/users/-guid-/lock
        """
        ...

    def unlock(self) -> None:
        """
        Unlock the user account.

        This method unlocks the specified user's account. You must have administrative privileges to unlock accounts other than your own.

        Returns
        -------
        None

        Examples
        --------
        Unlock a user's account:

        >>> user.unlock()

        See Also
        --------
        * https://docs.posit.co/connect/api/#post-/v1/users/-guid-/lock
        """
        ...

    def update(self, **attributes: Unpack[_UpdateUser]) -> None:
        """
        Update the user's attributes.

        Parameters
        ----------
        email : str, not required
            The new email address for the user. Default is `None`.
        username : str, not required
            The new username for the user. Default is `None`.
        first_name : str, not required
            The new first name for the user. Default is `None`.
        last_name : str, not required
            The new last name for the user. Default is `None`.
        user_role : Literal["administrator", "publisher", "viewer"], not required
            The new role for the user. Options are `'administrator'`, `'publisher'`, `'viewer'`. Default is `None`.

        Returns
        -------
        None

        Examples
        --------
        Update the user's email and role:

        >>> user.update(email="newemail@example.com", user_role="publisher")

        Update the user's first and last name:

        >>> user.update(first_name="Jane", last_name="Smith")

        See Also
        --------
        * https://docs.posit.co/connect/api/#put-/v1/users/-guid-
        """
        ...


# `Group` is still in the classic style, so it is not yet a `Resource`.
@runtime_checkable
class UserGroups(ResourceSequence["Group"], Protocol):  # pyright: ignore[reportInvalidTypeArguments]
    """The groups to which a user belongs."""

    def fetch(self) -> Iterable[Group]:
        """Fetch the groups to which the user belongs.

        Returns
        -------
        Iterable[Group]

        Examples
        --------
        ```python
        from posit.connect import Client

        client = Client("https://posit.example.com", "API_KEY")

        user = client.users.find("USER_GUID_HERE")
        groups = list(user.groups.fetch())
        ```

        See Also
        --------
        * https://docs.posit.co/connect/api/#get-/v1/groups/-group_guid-/members
        """
        ...

    def add(self, group: str | Group) -> None:
        """
        Add the user to the specified group.

        Parameters
        ----------
        group : str | Group
            The group guid or `Group` object to which the user will be added.

        Examples
        --------
        ```python
        from posit.connect import Client

        client = Client("https://posit.example.com", "API_KEY")

        group = client.groups.get("GROUP_GUID_HERE")
        user = client.users.find("USER_GUID_HERE")

        # Add the user to the group
        user.groups.add(group)

        # Add the user to a group by GUID
        user.groups.add("GROUP_GUID_HERE")
        ```

        See Also
        --------
        * https://docs.posit.co/connect/api/#post-/v1/groups/-group_guid-/members
        """
        ...

    def remove(self, group: str | Group) -> None:
        """
        Remove the user from the specified group.

        The group itself is not destroyed.

        Parameters
        ----------
        group : str | Group
            The group guid or `Group` object from which the user will be removed.

        Examples
        --------
        ```python
        from posit.connect import Client

        client = Client("https://posit.example.com", "API_KEY")

        group = client.groups.get("GROUP_GUID_HERE")
        user = client.users.find("USER_GUID_HERE")

        # Remove the user from the group
        user.groups.remove(group)

        # Remove the user from a group by GUID
        user.groups.remove("GROUP_GUID_HERE")
        ```

        See Also
        --------
        * https://docs.posit.co/connect/api/#delete-/v1/groups/-group_guid-/members/-user_guid-
        """
        ...


@runtime_checkable
class Users(ResourceSequence[User], Protocol):
    """The users on the Connect server."""

    def create(self, **attributes: Unpack[_CreateUser]) -> User:
        """
        Create a new user with the specified attributes.

        Applies when server setting 'Authentication.Provider' is set to 'ldap', 'oauth2', 'pam', 'password', 'proxy', or 'saml'.

        Parameters
        ----------
        username : str, required
            The user's desired username.
        password : str, not required
            Applies when server setting 'Authentication.Provider="password"'. Cannot be set when `user_must_set_password` is `True`.
        user_must_set_password : bool, not required
            If `True`, the user is prompted to set their password on first login. When `False`, the `password` parameter is used. Default is `False`. Applies when server setting 'Authentication.Provider="password"'.
        email : str, not required
            The user's email address.
        first_name : str, not required
            The user's first name.
        last_name : str, not required
            The user's last name.
        user_role : Literal["administrator", "publisher", "viewer"], not required
            The user role.  Options are `'administrator'`, `'publisher'`, `'viewer'`. Falls back to server setting 'Authorization.DefaultUserRole'.
        unique_id : str, maybe required
            Required when server is configured with SAML or OAuth2 (non-Google) authentication. Applies when server setting `ProxyAuth.UniqueIdHeader` is set.

        Returns
        -------
        User
            The newly created user.

        Examples
        --------
        Create a user with a predefined password:

        >>> user = client.users.create(
        ...     username="jdoe",
        ...     email="jdoe@example.com",
        ...     first_name="John",
        ...     last_name="Doe",
        ...     password="s3cur3p@ssword",
        ...     user_role="viewer",
        ... )

        Create a user who must set their own password:

        >>> user = client.users.create(
        ...     username="jdoe",
        ...     email="jdoe@example.com",
        ...     first_name="John",
        ...     last_name="Doe",
        ...     user_must_set_password=True,
        ...     user_role="viewer",
        ... )

        See Also
        --------
        * https://docs.posit.co/connect/api/#post-/v1/users
        """
        ...

    def fetch(self, **conditions: Unpack[_FetchUsers]) -> Iterable[User]:
        """
        Fetch the users matching the specified conditions.

        Users are read from Connect a page at a time, as the result is iterated.

        Parameters
        ----------
        prefix : str, not required
            Filter users by prefix (username, first name, or last name). The filter is case-insensitive.
        user_role : Literal["administrator", "publisher", "viewer"], not required
            Filter by user role. Options are `'administrator'`, `'publisher'`, `'viewer'`. Use `'|'` to represent logical OR (e.g., `'viewer|publisher'`).
        account_status : Literal["locked", "licensed", "inactive"], not required
            Filter by account status. Options are `'locked'`, `'licensed'`, `'inactive'`. Use `'|'` to represent logical OR. For example, `'locked|licensed'` includes users who are either locked or licensed.

        Returns
        -------
        Iterable[User]
            The users matching the specified conditions.

        Examples
        --------
        Fetch all users with a username, first name, or last name starting with 'jo':

        >>> users = client.users.fetch(prefix="jo")

        Fetch all users who are either viewers or publishers:

        >>> users = client.users.fetch(user_role="viewer|publisher")

        Fetch all users who are locked or licensed:

        >>> users = client.users.fetch(account_status="locked|licensed")

        See Also
        --------
        * https://docs.posit.co/connect/api/#get-/v1/users
        """
        ...

    def find(self, uid: str, /) -> User:
        """
        Find a user by their unique identifier (guid).

        Parameters
        ----------
        uid : str
            The unique identifier (guid) of the user to retrieve.

        Returns
        -------
        User

        Examples
        --------
        >>> user = client.users.find("123e4567-e89b-12d3-a456-426614174000")

        See Also
        --------
        * https://docs.posit.co/connect/api/#get-/v1/users/-guid-
        """
        ...

    def find_by(self, **conditions: Any) -> User | None:
        """
        Find the first user matching the specified conditions.

        There is no implied ordering, so if order matters, you should specify it yourself.

        Parameters
        ----------
        prefix : str, not required
            Filter users by prefix (username, first name, or last name). The filter is case-insensitive.
        user_role : Literal["administrator", "publisher", "viewer"], not required
            Filter by user role. Options are `'administrator'`, `'publisher'`, `'viewer'`. Use `'|'` to represent logical OR (e.g., `'viewer|publisher'`).
        account_status : Literal["locked", "licensed", "inactive"], not required
            Filter by account status. Options are `'locked'`, `'licensed'`, `'inactive'`. Use `'|'` to represent logical OR. For example, `'locked|licensed'` includes users who are either locked or licensed.
        **conditions : Any
            Field values the user must have, such as `username` or `email`. Connect does not
            filter by these, so users are read a page at a time until one matches.

        Returns
        -------
        User | None
            The first user matching the specified conditions, or `None` if no user is found.

        Examples
        --------
        Find a user with a username, first name, or last name starting with 'jo':

        >>> user = client.users.find_by(prefix="jo")

        Find the user with an exact username:

        >>> user = client.users.find_by(prefix="jdoe", username="jdoe")

        See Also
        --------
        * https://docs.posit.co/connect/api/#get-/v1/users
        """
        ...


class _User(_Updatable, User):
    @property
    def content(self) -> Content:
        return Content(self._ctx, owner_guid=self["guid"])

    @property
    def groups(self) -> UserGroups:
        return _UserGroups(self._ctx, user_guid=self["guid"])

    def lock(self, *, force: bool = False) -> None:
        if me.get(self._ctx)["guid"] == self["guid"] and not force:
            raise RuntimeError(
                "You cannot lock your own account. Set force=True to override this behavior.",
            )
        self._set_locked(True)

    def unlock(self) -> None:
        self._set_locked(False)

    def _set_locked(self, locked: bool) -> None:
        path = posixpath.join(self._path, "lock")
        self._ctx.client.post(path, json={"locked": locked})
        self["locked"] = locked


class _Users(_PaginatedResourceSequence, Users):
    _resource_class = _User

    def find_by(self, **conditions: Any) -> User | None:
        filters = {key: value for key, value in conditions.items() if key in _FILTERS}
        fields = {key: value for key, value in conditions.items() if key not in _FILTERS}
        return next(
            (user for user in self.fetch(**filters) if user.items() >= fields.items()),
            None,
        )


class _UserGroups(Sequence["Group"], UserGroups):
    """The groups a user belongs to, which Connect can only answer one group at a time.

    The shared sequence base always carries `create`, `find` and `find_by`, which here would
    create or find a group, not a membership.
    """

    def __init__(self, ctx: Context, *, user_guid: str) -> None:
        self._ctx = ctx
        self._user_guid = user_guid
        self._fetched: List[Group] | None = None

    def _resources(self) -> List[Group]:
        if self._fetched is None:
            self._fetched = list(self.fetch())
        return self._fetched

    def __getitem__(self, index):
        return self._resources()[index]

    def __len__(self) -> int:
        return len(self._resources())

    def __iter__(self) -> Iterator[Group]:
        return iter(self._resources())

    def __str__(self) -> str:
        return str(self._resources())

    def __repr__(self) -> str:
        return repr(self._resources())

    def fetch(self) -> Iterable[Group]:
        return [
            group
            for group in self._ctx.client.groups.find()
            for member in group.members.find()
            if member["guid"] == self._user_guid
        ]

    def add(self, group: str | Group) -> None:
        self._to_group(group).members.add(user_guid=self._user_guid)

    def remove(self, group: str | Group) -> None:
        self._to_group(group).members.delete(user_guid=self._user_guid)

    def _to_group(self, group: str | Group) -> Group:
        from .groups import Group

        if isinstance(group, Group):
            return group
        if not isinstance(group, str):
            raise TypeError(f"`group=` must be a `str | Group`. Received {group}")
        if not group:
            raise ValueError("`group=` must not be empty.")
        return self._ctx.client.groups.get(group)
