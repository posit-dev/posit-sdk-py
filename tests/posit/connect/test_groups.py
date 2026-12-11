import pytest
import responses
from responses import matchers

from posit.connect.client import Client

from .api import load_mock_dict

GROUP_GUID = "6f300623-1e0c-48e6-a473-ddf630c0c0c3"
GROUPS_URL = "https://connect.example/__api__/v1/groups"
GROUP_URL = f"{GROUPS_URL}/{GROUP_GUID}"
MEMBERS_URL = f"{GROUP_URL}/members"
USERS_URL = "https://connect.example/__api__/v1/users"


def mock_groups_fetch(**params):
    return responses.get(
        GROUPS_URL,
        json=load_mock_dict("v1/groups.json"),
        match=[matchers.query_param_matcher({"page_number": 1, "page_size": 500, **params})],
    )


def find_group(client: Client):
    responses.get(GROUP_URL, json=load_mock_dict(f"v1/groups/{GROUP_GUID}.json"))
    return client.groups.find(GROUP_GUID)


def find_user(client: Client, guid: str = "user-guid"):
    responses.get(f"{USERS_URL}/{guid}", json={"guid": guid, "username": "bob"})
    return client.users.find(guid)


class TestGroup:
    @responses.activate
    def test_fields(self):
        client = Client("https://connect.example", "12345")
        group = find_group(client)

        assert group["guid"] == GROUP_GUID
        assert group["name"] == "Friends"
        assert group["owner_guid"] == "20a79ce3-6e87-4522-9faf-be24228800a4"

    @responses.activate
    def test_attribute_access_is_removed(self):
        client = Client("https://connect.example", "12345")
        group = find_group(client)

        assert not hasattr(group, "name")

    @responses.activate
    def test_destroy(self):
        mock_delete = responses.delete(GROUP_URL)
        client = Client("https://connect.example", "12345")
        group = find_group(client)

        group.destroy()

        assert mock_delete.call_count == 1


class TestGroups:
    @responses.activate
    def test_iterate(self):
        mock_get = mock_groups_fetch()
        client = Client("https://connect.example", "12345")

        assert [group["name"] for group in client.groups] == ["Empty Friends", "Friends"]
        assert mock_get.call_count == 1

    @responses.activate
    def test_fetched_once(self):
        mock_get = mock_groups_fetch()
        client = Client("https://connect.example", "12345")

        groups = client.groups
        assert len(groups) == 2
        assert groups[1]["name"] == "Friends"
        assert mock_get.call_count == 1

        assert len(client.groups) == 2
        assert mock_get.call_count == 2

    @responses.activate
    def test_fetch_prefix(self):
        mock_get = mock_groups_fetch(prefix="fri")
        client = Client("https://connect.example", "12345")

        groups = list(client.groups.fetch(prefix="fri"))

        assert len(groups) == 2
        assert mock_get.call_count == 1

    @responses.activate
    def test_find(self):
        mock_get = responses.get(GROUP_URL, json=load_mock_dict(f"v1/groups/{GROUP_GUID}.json"))
        client = Client("https://connect.example", "12345")

        group = client.groups.find(GROUP_GUID)

        assert group["name"] == "Friends"
        assert mock_get.call_count == 1

    @responses.activate
    def test_find_by_prefix(self):
        mock_get = mock_groups_fetch(prefix="fri")
        client = Client("https://connect.example", "12345")

        group = client.groups.find_by(prefix="fri")

        assert group is not None
        assert group["name"] == "Empty Friends"
        assert mock_get.call_count == 1

    @responses.activate
    def test_find_by_field_is_not_sent_to_connect(self):
        mock_get = mock_groups_fetch()
        client = Client("https://connect.example", "12345")

        group = client.groups.find_by(name="Friends")

        assert group is not None
        assert group["guid"] == GROUP_GUID
        assert client.groups.find_by(name="Strangers") is None
        assert mock_get.call_count == 2

    @responses.activate
    def test_create(self):
        mock_post = responses.post(
            GROUPS_URL,
            json=load_mock_dict(f"v1/groups/{GROUP_GUID}.json"),
            match=[matchers.json_params_matcher({"name": "Friends", "unique_id": None})],
        )
        mock_delete = responses.delete(GROUP_URL)
        client = Client("https://connect.example", "12345")

        group = client.groups.create(name="Friends", unique_id=None)

        assert group["guid"] == GROUP_GUID
        assert mock_post.call_count == 1

        group.destroy()
        assert mock_delete.call_count == 1

    def test_removed_names(self):
        client = Client("https://connect.example", "12345")

        for name in ("get", "find_one"):
            assert not hasattr(client.groups, name)


class TestGroupMembers:
    @responses.activate
    def test_iterate(self):
        members = load_mock_dict(f"v1/groups/{GROUP_GUID}/members.json")
        mock_get = responses.get(
            MEMBERS_URL,
            json=members,
            match=[matchers.query_param_matcher({"page_number": 1, "page_size": 500})],
        )
        mock_lock = responses.post(f"{USERS_URL}/{members['results'][0]['guid']}/lock")
        client = Client("https://connect.example", "12345")
        group = find_group(client)

        group_users = group.members

        assert len(group_users) == 2
        assert [user["guid"] for user in group_users] == [
            member["guid"] for member in members["results"]
        ]
        assert mock_get.call_count == 1

        # A member is a user, addressed under the server's users.
        group_users[0].unlock()
        assert mock_lock.call_count == 1

    @responses.activate
    def test_fetched_once(self):
        mock_get = responses.get(
            MEMBERS_URL, json=load_mock_dict(f"v1/groups/{GROUP_GUID}/members.json")
        )
        client = Client("https://connect.example", "12345")
        group = find_group(client)

        members = group.members
        assert len(members) == 2
        assert members[0]["guid"]
        assert mock_get.call_count == 1

        assert len(group.members) == 2
        assert mock_get.call_count == 2

    @responses.activate
    def test_fetch(self):
        mock_get = responses.get(
            MEMBERS_URL, json=load_mock_dict(f"v1/groups/{GROUP_GUID}/members.json")
        )
        client = Client("https://connect.example", "12345")
        group = find_group(client)

        assert len(list(group.members.fetch())) == 2
        assert mock_get.call_count == 1

    @responses.activate
    def test_add(self):
        mock_add = responses.post(
            MEMBERS_URL,
            json=[],
            match=[matchers.json_params_matcher({"user_guid": "user-guid"})],
        )
        client = Client("https://connect.example", "12345")
        group = find_group(client)
        user = find_user(client)

        group.members.add(user)
        group.members.add(user_guid=user["guid"])
        assert mock_add.call_count == 2

        with pytest.raises(TypeError):
            group.members.add("not-a-user")  # pyright: ignore[reportArgumentType, reportCallIssue]
        with pytest.raises(TypeError):
            group.members.add(group_guid=42)  # pyright: ignore[reportCallIssue]
        with pytest.raises(ValueError):
            group.members.add(user, user_guid=user["guid"])  # pyright: ignore[reportCallIssue]
        with pytest.raises(ValueError):
            group.members.add(user_guid="")
        assert mock_add.call_count == 2

    @responses.activate
    def test_remove(self):
        mock_remove = responses.delete(f"{MEMBERS_URL}/user-guid", json=[])
        client = Client("https://connect.example", "12345")
        group = find_group(client)
        user = find_user(client)

        group.members.remove(user)
        group.members.remove(user_guid=user["guid"])
        assert mock_remove.call_count == 2

        with pytest.raises(TypeError):
            group.members.remove("not-a-user")  # pyright: ignore[reportArgumentType, reportCallIssue]
        with pytest.raises(TypeError):
            group.members.remove(group_guid=42)  # pyright: ignore[reportCallIssue]
        with pytest.raises(ValueError):
            group.members.remove(user, user_guid=user["guid"])  # pyright: ignore[reportCallIssue]
        with pytest.raises(ValueError):
            group.members.remove(user_guid="")
        assert mock_remove.call_count == 2

    @responses.activate
    def test_removed_names(self):
        client = Client("https://connect.example", "12345")
        group = find_group(client)

        for name in ("find", "find_one", "delete", "create", "find_by"):
            assert not hasattr(group.members, name)
