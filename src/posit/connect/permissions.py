"""Permission resources."""

from __future__ import annotations

from typing_extensions import (
    TYPE_CHECKING,
    Any,
    Iterable,
    Mapping,
    Protocol,
    overload,
    runtime_checkable,
)

from .resources import Resource, ResourceSequence, _Destroyable, _ResourceSequence, _Updatable

if TYPE_CHECKING:
    from .groups import Group
    from .users import User


class Permission(Resource, Protocol):
    def destroy(self) -> None:
        """Destroy the permission.

        The principal loses the access to the content item that this permission granted.
        """
        ...

    def update(self, **attributes: Any) -> None:
        """Update the permission.

        Parameters
        ----------
        role : str
            The principal role. Either `"viewer"` or `"owner"`.
        **attributes : Any
            Other permission fields to send to Connect.

        Examples
        --------
        >>> permission.update(role="owner")
        """
        ...


@runtime_checkable
class Permissions(ResourceSequence[Permission], Protocol):
    @overload
    def create(self, /, *, principal_guid: str, principal_type: str, role: str) -> Permission: ...

    @overload
    def create(self, principal: User | Group, /, *, role: str) -> Permission: ...

    def create(self, principal: User | Group | None = None, /, **attributes: Any) -> Permission:
        """Create a permission.

        Grant a user or a group access to the content item.

        Parameters
        ----------
        principal : User | Group
            The user or group to grant access to. Use this or `principal_guid` and
            `principal_type`, not both.
        principal_guid : str
            User guid or group guid.
        principal_type : str
            The principal type. Either `"user"` or `"group"`.
        role : str
            The principal role. Either `"viewer"` or `"owner"`.

        Returns
        -------
        Permission
            The created permission.

        Raises
        ------
        TypeError
            If `principal` is neither a user nor a group.
        ValueError
            If `principal` is given together with `principal_guid` or `principal_type`.

        Examples
        --------
        ```python
        from posit import connect

        client = connect.Client()
        content_item = client.content.get(content_guid)

        # New permission role
        role = "viewer"  # Or "owner"

        # Example groups and users
        groups = client.groups.find(prefix="GROUP_NAME_PREFIX_HERE")
        group = groups[0]
        user = client.users.get("USER_GUID_HERE")
        users_and_groups = [user, *groups]

        # Add a group permission
        content_item.permissions.create(group, role=role)
        # Add a user permission
        content_item.permissions.create(user, role=role)

        # Add many group and user permissions with the same role
        for principal in users_and_groups:
            content_item.permissions.create(principal, role=role)

        # Add a group permission manually
        content_item.permissions.create(
            principal_guid=group["guid"],
            principal_type="group",
            role=role,
        )
        # Add a user permission manually
        content_item.permissions.create(
            principal_guid=user["guid"],
            principal_type="user",
            role=role,
        )

        # Confirm new permissions
        list(content_item.permissions)
        ```
        """
        ...

    def fetch(self, **conditions: Any) -> Iterable[Permission]:
        """Fetch the content item's permissions.

        Parameters
        ----------
        **conditions : Any
            Field values each permission must have, for example `role="owner"`.

        Returns
        -------
        Iterable[Permission]
        """
        ...

    def find(self, uid: str, /) -> Permission:
        """Find a permission by its identifier.

        Parameters
        ----------
        uid : str
            The permission id.

        Returns
        -------
        Permission
        """
        ...

    def find_by(self, **conditions: Any) -> Permission | None:
        """Find the first permission matching the specified conditions.

        There is no implied ordering, so if order matters, you should specify it yourself.

        Parameters
        ----------
        **conditions : Any
            Field values the permission must have, for example `principal_guid=user["guid"]`.

        Returns
        -------
        Permission | None
            The first permission matching the conditions, or `None` if no match is found.
        """
        ...

    def destroy(self, permission: str | Group | User | Permission, /) -> None:
        """Destroy one of the content item's permissions.

        Parameters
        ----------
        permission : str | Group | User | Permission
            The permission to destroy. A `str` is the permission id. A `Group` or `User` destroys
            the permission granted to that principal.

        Raises
        ------
        ValueError
            If a `Group` or `User` is given that has no permission on the content item.
        TypeError
            If `permission` is none of the accepted types.

        Examples
        --------
        ```python
        from posit import connect

        #### User-defined inputs ####
        # 1. specify the guid for the content item
        content_guid = "CONTENT_GUID_HERE"
        # 2. specify either the principal_guid or group name prefix
        principal_guid = "USER_OR_GROUP_GUID_HERE"
        group_name_prefix = "GROUP_NAME_PREFIX_HERE"
        ############################

        client = connect.Client()
        content_item = client.content.get(content_guid)

        # Destroy the permission of a user (if principal_guid is a user)
        user = client.users.get(principal_guid)
        content_item.permissions.destroy(user)

        # Destroy the permission of a group (if principal_guid is a group)
        group = client.groups.get(principal_guid)
        content_item.permissions.destroy(group)

        # Destroy the permissions of all groups with a matching prefix name
        groups = client.groups.find(prefix=group_name_prefix)
        for group in groups:
            content_item.permissions.destroy(group)

        # Confirm new permissions
        list(content_item.permissions)
        ```
        """
        ...


def _principal_type(principal: object) -> str | None:
    # Avoid circular imports
    from .groups import Group
    from .users import User

    if isinstance(principal, User):
        return "user"
    if isinstance(principal, Group):
        return "group"
    # Protocol-style users and groups have no class to check, so they are told apart by fields.
    if isinstance(principal, Mapping) and "guid" in principal:
        if "username" in principal:
            return "user"
        if "name" in principal:
            return "group"
    return None


class _Permission(_Destroyable, _Updatable, Permission):
    def update(self, **attributes: Any) -> None:  # pyright: ignore[reportIncompatibleMethodOverride]
        # Connect requires the principal and role on every update, not only the changed fields.
        super().update(
            **{
                "principal_guid": self.get("principal_guid"),
                "principal_type": self.get("principal_type"),
                "role": self.get("role"),
                **attributes,
            }
        )


class _Permissions(_ResourceSequence, Permissions):
    _resource_class = _Permission

    def create(self, principal: User | Group | None = None, /, **attributes: Any) -> Permission:
        if principal is not None:
            principal_type = _principal_type(principal)
            if principal_type is None:
                raise TypeError(f"Invalid argument type: {type(principal).__name__}")
            if "principal_guid" in attributes:
                raise ValueError("'principal_guid' can not be defined with `principal` present.")
            if "principal_type" in attributes:
                raise ValueError("'principal_type' can not be defined with `principal` present.")
            attributes["principal_guid"] = principal["guid"]
            attributes["principal_type"] = principal_type

        return super().create(**attributes)

    def find(self, *args: str) -> Permission:
        # Connect has returned permission ids as numbers as well as strings.
        return super().find(*map(str, args))

    def fetch(self, **conditions: Any) -> Iterable[Permission]:
        # Connect does not filter permissions, so conditions are matched here and not sent.
        return [
            permission
            for permission in super().fetch()
            if permission.items() >= conditions.items()
        ]

    def destroy(self, permission: str | Group | User | Permission, /) -> None:
        if isinstance(permission, str):
            self.find(permission).destroy()
        elif isinstance(permission, _Permission):
            permission.destroy()
        elif _principal_type(permission) is not None:
            principal_guid: str = permission["guid"]  # pyright: ignore[reportIndexIssue]
            granted = self.find_by(principal_guid=principal_guid)
            if granted is None:
                raise ValueError(f"Permission with principal_guid '{principal_guid}' not found.")
            granted.destroy()
        else:
            raise TypeError(
                f"destroy() expected `permission=` to have type `str | User | Group | Permission`. Received `{permission}` of type `{type(permission)}`.",
            )
