import pytest
import responses
from responses import matchers

from posit.connect import Client

from .api import load_mock, load_mock_dict, load_mock_list

CONTENT_GUID = "f2f37341-e21d-3d80-c698-a935ad614066"
USER_GUID = "20a79ce3-6e87-4522-9faf-be24228800a4"
GROUP_GUID = "6f300623-1e0c-48e6-a473-ddf630c0c0c3"
USER_PERMISSION_ID = "94"
GROUP_PERMISSION_ID = "59"

CONTENT_URL = f"https://connect.example/__api__/v1/content/{CONTENT_GUID}"
PERMISSIONS_URL = f"{CONTENT_URL}/permissions"


def content_permissions(client: Client):
    responses.get(CONTENT_URL, json=load_mock(f"v1/content/{CONTENT_GUID}.json"))
    return client.content.get(CONTENT_GUID).permissions


def mock_permissions_fetch():
    return responses.get(
        PERMISSIONS_URL,
        json=load_mock(f"v1/content/{CONTENT_GUID}/permissions.json"),
        # conditions are matched locally, never sent to Connect
        match=[matchers.query_param_matcher({})],
    )


def mock_permission_get(uid: str = USER_PERMISSION_ID):
    return responses.get(
        f"{PERMISSIONS_URL}/{uid}",
        json=load_mock(f"v1/content/{CONTENT_GUID}/permissions/{uid}.json"),
    )


def classic_user(client: Client):
    responses.get(
        f"https://connect.example/__api__/v1/users/{USER_GUID}",
        json=load_mock(f"v1/users/{USER_GUID}.json"),
    )
    return client.users.get(USER_GUID)


def classic_group(client: Client):
    responses.get(
        f"https://connect.example/__api__/v1/groups/{GROUP_GUID}",
        json=load_mock(f"v1/groups/{GROUP_GUID}.json"),
    )
    return client.groups.get(GROUP_GUID)


class TestPermissionDestroy:
    @responses.activate
    def test(self):
        mock_permission_get()
        mock_delete = responses.delete(f"{PERMISSIONS_URL}/{USER_PERMISSION_ID}")

        c = Client("https://connect.example", "12345")
        permission = content_permissions(c).find(USER_PERMISSION_ID)

        permission.destroy()

        assert mock_delete.call_count == 1


class TestPermissionUpdate:
    @responses.activate
    def test_request_shape(self):
        fake_permission = load_mock_dict(
            f"v1/content/{CONTENT_GUID}/permissions/{USER_PERMISSION_ID}.json"
        )
        mock_permission_get()
        mock_put = responses.put(
            f"{PERMISSIONS_URL}/{USER_PERMISSION_ID}",
            json=fake_permission,
            match=[
                matchers.json_params_matcher(
                    {
                        # the permission's own principal and role are always sent
                        "principal_guid": fake_permission["principal_guid"],
                        "principal_type": fake_permission["principal_type"],
                        "role": fake_permission["role"],
                        "extraneous": "extraneous",
                    },
                ),
            ],
        )

        c = Client("https://connect.example", "12345")
        permission = content_permissions(c).find(USER_PERMISSION_ID)

        permission.update(extraneous="extraneous")

        assert mock_put.call_count == 1

    @responses.activate
    def test_role_update(self):
        fake_permission = load_mock_dict(
            f"v1/content/{CONTENT_GUID}/permissions/{USER_PERMISSION_ID}.json"
        )
        old_role = fake_permission["role"]
        new_role = "viewer"
        assert old_role != new_role

        mock_permission_get()
        responses.put(
            f"{PERMISSIONS_URL}/{USER_PERMISSION_ID}",
            json={**fake_permission, "role": new_role},
            match=[
                matchers.json_params_matcher(
                    {
                        "principal_guid": fake_permission["principal_guid"],
                        "principal_type": fake_permission["principal_type"],
                        "role": new_role,
                    },
                ),
            ],
        )

        c = Client("https://connect.example", "12345")
        permission = content_permissions(c).find(USER_PERMISSION_ID)

        assert permission["role"] == old_role
        permission.update(role=new_role)
        assert permission["role"] == new_role


class TestPermissionFields:
    @responses.activate
    def test_fields_are_read_by_key_only(self):
        mock_permission_get()

        c = Client("https://connect.example", "12345")
        permission = content_permissions(c).find(USER_PERMISSION_ID)

        assert permission["role"] == "owner"
        with pytest.raises(AttributeError):
            _ = permission.role  # pyright: ignore[reportAttributeAccessIssue]


class TestPermissionsSequence:
    @responses.activate
    def test_reads_fetch_once(self):
        fake_permissions = load_mock_list(f"v1/content/{CONTENT_GUID}/permissions.json")
        mock_list = mock_permissions_fetch()

        c = Client("https://connect.example", "12345")
        permissions = content_permissions(c)

        assert len(permissions) == len(fake_permissions)
        assert list(permissions) == fake_permissions
        assert permissions[0] == fake_permissions[0]
        assert mock_list.call_count == 1


class TestPermissionsCreate:
    @responses.activate
    def test(self):
        fake_permission = load_mock_dict(
            f"v1/content/{CONTENT_GUID}/permissions/{USER_PERMISSION_ID}.json"
        )
        body = {
            "principal_guid": fake_permission["principal_guid"],
            "principal_type": fake_permission["principal_type"],
            "role": fake_permission["role"],
        }
        responses.post(
            PERMISSIONS_URL,
            json=fake_permission,
            match=[matchers.json_params_matcher(body)],
        )

        c = Client("https://connect.example", "12345")
        permission = content_permissions(c).create(**body)

        assert permission == fake_permission

    @responses.activate
    def test_created_permission_can_be_destroyed(self):
        fake_permission = load_mock_dict(
            f"v1/content/{CONTENT_GUID}/permissions/{USER_PERMISSION_ID}.json"
        )
        responses.post(PERMISSIONS_URL, json=fake_permission)
        mock_delete = responses.delete(f"{PERMISSIONS_URL}/{USER_PERMISSION_ID}")

        c = Client("https://connect.example", "12345")
        permission = content_permissions(c).create(
            principal_guid=USER_GUID, principal_type="user", role="owner"
        )
        permission.destroy()

        assert mock_delete.call_count == 1

    @responses.activate
    def test_assertions(self):
        c = Client("https://connect.example", "12345")
        permissions = content_permissions(c)
        user = classic_user(c)

        with pytest.raises(TypeError, match="str"):
            permissions.create(  # pyright: ignore[reportCallIssue]
                "not a user or group",
            )
        with pytest.raises(TypeError, match="dict"):
            permissions.create(
                {"guid": "neither a user nor a group"},  # pyright: ignore[reportArgumentType]
                role="viewer",
            )
        with pytest.raises(ValueError, match="principal_guid"):
            permissions.create(  # pyright: ignore[reportCallIssue]
                user,
                principal_guid=USER_GUID,
            )
        with pytest.raises(ValueError, match="principal_type"):
            permissions.create(  # pyright: ignore[reportCallIssue]
                user,
                principal_type="viewer",
            )

    @responses.activate
    def test_user_group(self):
        fake_permissions = load_mock_list(f"v1/content/{CONTENT_GUID}/permissions.json")
        fake_user_permission, fake_group_permission = fake_permissions
        res_user = responses.post(
            PERMISSIONS_URL,
            json=fake_user_permission,
            match=[
                matchers.json_params_matcher(
                    {"principal_guid": USER_GUID, "principal_type": "user", "role": "owner"}
                )
            ],
        )
        res_group = responses.post(
            PERMISSIONS_URL,
            json=fake_group_permission,
            match=[
                matchers.json_params_matcher(
                    {"principal_guid": GROUP_GUID, "principal_type": "group", "role": "viewer"}
                )
            ],
        )

        c = Client("https://connect.example", "12345")
        permissions = content_permissions(c)

        user_perm = permissions.create(classic_user(c), role="owner")
        group_perm = permissions.create(classic_group(c), role="viewer")

        assert res_user.call_count == 1
        assert res_group.call_count == 1
        assert [user_perm, group_perm] == fake_permissions

    @responses.activate
    def test_user_group_recognised_by_fields(self):
        """Stands in for Protocol-style users and groups, which are plain mappings of fields."""
        fake_permissions = load_mock_list(f"v1/content/{CONTENT_GUID}/permissions.json")
        fake_user_permission, fake_group_permission = fake_permissions
        res_user = responses.post(
            PERMISSIONS_URL,
            json=fake_user_permission,
            match=[
                matchers.json_params_matcher(
                    {"principal_guid": USER_GUID, "principal_type": "user", "role": "owner"}
                )
            ],
        )
        res_group = responses.post(
            PERMISSIONS_URL,
            json=fake_group_permission,
            match=[
                matchers.json_params_matcher(
                    {"principal_guid": GROUP_GUID, "principal_type": "group", "role": "viewer"}
                )
            ],
        )

        c = Client("https://connect.example", "12345")
        permissions = content_permissions(c)
        user = load_mock_dict(f"v1/users/{USER_GUID}.json")
        group = load_mock_dict(f"v1/groups/{GROUP_GUID}.json")

        permissions.create(user, role="owner")  # pyright: ignore[reportArgumentType, reportCallIssue]
        permissions.create(group, role="viewer")  # pyright: ignore[reportArgumentType, reportCallIssue]

        assert res_user.call_count == 1
        assert res_group.call_count == 1


class TestPermissionsFetch:
    @responses.activate
    def test(self):
        fake_permissions = load_mock_list(f"v1/content/{CONTENT_GUID}/permissions.json")
        mock_permissions_fetch()

        c = Client("https://connect.example", "12345")
        permissions = content_permissions(c).fetch()

        assert list(permissions) == fake_permissions

    @responses.activate
    def test_conditions(self):
        fake_permissions = load_mock_list(f"v1/content/{CONTENT_GUID}/permissions.json")
        mock_list = mock_permissions_fetch()

        c = Client("https://connect.example", "12345")
        permissions = content_permissions(c).fetch(principal_type="group")

        assert list(permissions) == [fake_permissions[1]]
        assert mock_list.call_count == 1


class TestPermissionsFindBy:
    @responses.activate
    def test(self):
        fake_permissions = load_mock_list(f"v1/content/{CONTENT_GUID}/permissions.json")
        mock_list = mock_permissions_fetch()

        c = Client("https://connect.example", "12345")
        permission = content_permissions(c).find_by(principal_guid=GROUP_GUID)

        assert permission == fake_permissions[1]
        assert mock_list.call_count == 1

    @responses.activate
    def test_no_match(self):
        mock_permissions_fetch()

        c = Client("https://connect.example", "12345")

        assert content_permissions(c).find_by(principal_guid="not-a-principal") is None


class TestPermissionsCreateClassicPrincipal:
    @responses.activate
    def test_user_built_from_a_guid(self):
        from posit.connect.users import User

        fake_permission = load_mock_dict(
            f"v1/content/{CONTENT_GUID}/permissions/{USER_PERMISSION_ID}.json"
        )
        mock_post = responses.post(
            PERMISSIONS_URL,
            json=fake_permission,
            match=[
                matchers.json_params_matcher(
                    {"principal_guid": USER_GUID, "principal_type": "user", "role": "owner"}
                )
            ],
        )

        c = Client("https://connect.example", "12345")
        permissions = content_permissions(c)

        permissions.create(User(c._ctx, guid=USER_GUID), role="owner")

        assert mock_post.call_count == 1


class TestPermissionsFind:
    @responses.activate
    def test_numeric_id(self):
        mock_get = mock_permission_get()

        c = Client("https://connect.example", "12345")
        permission = content_permissions(c).find(94)  # pyright: ignore[reportArgumentType]

        assert permission["id"] == USER_PERMISSION_ID
        assert mock_get.call_count == 1

    @responses.activate
    def test(self):
        fake_permission = load_mock(
            f"v1/content/{CONTENT_GUID}/permissions/{USER_PERMISSION_ID}.json"
        )
        mock_get = mock_permission_get()

        c = Client("https://connect.example", "12345")
        permission = content_permissions(c).find(USER_PERMISSION_ID)

        assert permission == fake_permission
        assert mock_get.call_count == 1


class TestPermissionsDestroy:
    @responses.activate
    def test_destroy(self):
        mock_list = mock_permissions_fetch()
        mock_get = mock_permission_get()
        mock_user_permission_delete = responses.delete(f"{PERMISSIONS_URL}/{USER_PERMISSION_ID}")
        mock_group_permission_delete = responses.delete(f"{PERMISSIONS_URL}/{GROUP_PERMISSION_ID}")

        c = Client("https://connect.example", "12345")
        permissions = content_permissions(c)
        user = classic_user(c)
        group = classic_group(c)
        permission = permissions.find(USER_PERMISSION_ID)
        assert mock_get.call_count == 1

        permissions.destroy(USER_PERMISSION_ID)
        permissions.destroy(permission)
        permissions.destroy(user)
        permissions.destroy(group)

        # one fetch each for the user and the group
        assert mock_list.call_count == 2
        # one more find, for the permission id
        assert mock_get.call_count == 2
        # by id, by permission and by user
        assert mock_user_permission_delete.call_count == 3
        assert mock_group_permission_delete.call_count == 1

    @responses.activate
    def test_principal_without_permission(self):
        responses.get(PERMISSIONS_URL, json=[])

        c = Client("https://connect.example", "12345")
        permissions = content_permissions(c)

        with pytest.raises(ValueError, match=USER_GUID):
            permissions.destroy(classic_user(c))

    @responses.activate
    def test_invalid_type(self):
        c = Client("https://connect.example", "12345")
        permissions = content_permissions(c)

        with pytest.raises(TypeError):
            permissions.destroy(
                42  # pyright: ignore[reportArgumentType]
            )
        with pytest.raises(TypeError):
            permissions.destroy(
                {"guid": "neither a user nor a group"}  # pyright: ignore[reportArgumentType]
            )
