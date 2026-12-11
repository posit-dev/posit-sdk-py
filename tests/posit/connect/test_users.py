from unittest.mock import Mock

import pytest
import requests
import responses
from responses import matchers

from posit.connect.client import Client
from posit.connect.groups import Group

from .api import load_mock, load_mock_dict

session = Mock()
url = Mock()


class TestUserContent:
    """Check behavior of content attribute."""

    @responses.activate
    def test_find(self):
        """Check GET /v1/content call includes owner_guid query parameter."""
        # behavior
        mock_get_user = responses.get(
            "https://connect.example/__api__/v1/users/20a79ce3-6e87-4522-9faf-be24228800a4",
            json=load_mock("v1/users/20a79ce3-6e87-4522-9faf-be24228800a4.json"),
        )

        mock_get_content = responses.get(
            "https://connect.example/__api__/v1/content",
            json=load_mock("v1/content?owner_guid=20a79ce3-6e87-4522-9faf-be24228800a4.json"),
            match=[
                matchers.query_param_matcher(
                    {"owner_guid": "20a79ce3-6e87-4522-9faf-be24228800a4"},
                    strict_match=False,
                ),
            ],
        )

        # setup
        c = Client(api_key="12345", url="https://connect.example/")
        user = c.users.find("20a79ce3-6e87-4522-9faf-be24228800a4")

        # invoke
        content = user.content.find()

        # assert
        assert mock_get_user.call_count == 1
        assert mock_get_content.call_count == 1
        assert len(content) == 1


class TestUserLock:
    @responses.activate
    def test_lock(self):
        responses.get(
            "https://connect.example/__api__/v1/users/a1b2c3d4-e5f6-g7h8-i9j0-k1l2m3n4o5p6",
            json=load_mock("v1/users/a1b2c3d4-e5f6-g7h8-i9j0-k1l2m3n4o5p6.json"),
        )
        c = Client(api_key="12345", url="https://connect.example/")
        user = c.users.find("a1b2c3d4-e5f6-g7h8-i9j0-k1l2m3n4o5p6")
        assert user["guid"] == "a1b2c3d4-e5f6-g7h8-i9j0-k1l2m3n4o5p6"

        responses.get(
            "https://connect.example/__api__/v1/user",
            json=load_mock("v1/users/20a79ce3-6e87-4522-9faf-be24228800a4.json"),
        )
        responses.post(
            "https://connect.example/__api__/v1/users/a1b2c3d4-e5f6-g7h8-i9j0-k1l2m3n4o5p6/lock",
            match=[responses.matchers.json_params_matcher({"locked": True})],
        )
        user.lock()
        assert user["locked"]

    @responses.activate
    def test_lock_self_true(self):
        responses.get(
            "https://connect.example/__api__/v1/users/20a79ce3-6e87-4522-9faf-be24228800a4",
            json=load_mock("v1/users/20a79ce3-6e87-4522-9faf-be24228800a4.json"),
        )
        c = Client(api_key="12345", url="https://connect.example/")
        user = c.users.find("20a79ce3-6e87-4522-9faf-be24228800a4")
        assert user["guid"] == "20a79ce3-6e87-4522-9faf-be24228800a4"

        responses.get(
            "https://connect.example/__api__/v1/user",
            json=load_mock("v1/users/20a79ce3-6e87-4522-9faf-be24228800a4.json"),
        )
        responses.post(
            "https://connect.example/__api__/v1/users/20a79ce3-6e87-4522-9faf-be24228800a4/lock",
            match=[responses.matchers.json_params_matcher({"locked": True})],
        )
        user.lock(force=True)
        assert user["locked"]

    @responses.activate
    def test_lock_self_false(self):
        responses.get(
            "https://connect.example/__api__/v1/users/20a79ce3-6e87-4522-9faf-be24228800a4",
            json=load_mock("v1/users/20a79ce3-6e87-4522-9faf-be24228800a4.json"),
        )
        c = Client(api_key="12345", url="https://connect.example/")
        user = c.users.find("20a79ce3-6e87-4522-9faf-be24228800a4")
        assert user["guid"] == "20a79ce3-6e87-4522-9faf-be24228800a4"

        responses.get(
            "https://connect.example/__api__/v1/user",
            json=load_mock("v1/users/20a79ce3-6e87-4522-9faf-be24228800a4.json"),
        )
        responses.post(
            "https://connect.example/__api__/v1/users/20a79ce3-6e87-4522-9faf-be24228800a4/lock",
            match=[responses.matchers.json_params_matcher({"locked": True})],
        )
        with pytest.raises(RuntimeError):
            user.lock(force=False)
        assert not user["locked"]


class TestUserUnlock:
    @responses.activate
    def test_unlock(self):
        responses.get(
            "https://connect.example/__api__/v1/users/20a79ce3-6e87-4522-9faf-be24228800a4",
            json=load_mock("v1/users/20a79ce3-6e87-4522-9faf-be24228800a4.json"),
        )
        c = Client(api_key="12345", url="https://connect.example/")
        user = c.users.find("20a79ce3-6e87-4522-9faf-be24228800a4")
        assert user["guid"] == "20a79ce3-6e87-4522-9faf-be24228800a4"

        responses.post(
            "https://connect.example/__api__/v1/users/20a79ce3-6e87-4522-9faf-be24228800a4/lock",
            match=[responses.matchers.json_params_matcher({"locked": False})],
        )
        user.unlock()
        assert not user["locked"]


class TestUserGroups:
    @responses.activate
    def test_groups(self):
        # Get user
        carlos_guid = "20a79ce3-6e87-4522-9faf-be24228800a4"
        carlos_empty_group_guid = "empty-group-guid"
        responses.get(
            f"https://connect.example/__api__/v1/users/{carlos_guid}",
            json=load_mock_dict(f"v1/users/{carlos_guid}.json"),
        )
        responses.get(
            f"https://connect.example/__api__/v1/groups/{carlos_empty_group_guid}/members?page_number=1&page_size=500",
            json=load_mock_dict(f"v1/groups/{carlos_empty_group_guid}/members.json"),
        )
        responses.get(
            "https://connect.example/__api__/v1/users",
            json=load_mock_dict("v1/users?page_number=1&page_size=500.jsonc"),
        )
        # Get groups
        responses.get(
            "https://connect.example/__api__/v1/groups",
            json=load_mock_dict("v1/groups.json"),
        )
        # Get group members
        group_guid = "6f300623-1e0c-48e6-a473-ddf630c0c0c3"
        responses.get(
            f"https://connect.example/__api__/v1/groups/{group_guid}/members",
            json=load_mock_dict(f"v1/groups/{group_guid}/members.json"),
        )

        client = Client("https://connect.example/", "12345")

        carlos = client.users.find(carlos_guid)
        assert len(carlos.groups) == 0

        user = client.users[1]
        assert user["guid"] == "87c12c08-11cd-4de1-8da3-12a7579c4998"

        groups = user.groups
        assert len(groups) == 1
        assert [group["name"] for group in groups] == ["Friends"]
        assert [group["name"] for group in groups.fetch()] == ["Friends"]

    @responses.activate
    def test_groups_are_fetched_once(self):
        user_guid = "87c12c08-11cd-4de1-8da3-12a7579c4998"
        group_guid = "6f300623-1e0c-48e6-a473-ddf630c0c0c3"
        responses.get(
            f"https://connect.example/__api__/v1/users/{user_guid}",
            json={"guid": user_guid, "username": "bob"},
        )
        mock_groups = responses.get(
            "https://connect.example/__api__/v1/groups",
            json=load_mock_dict("v1/groups.json"),
        )
        responses.get(
            f"https://connect.example/__api__/v1/groups/{group_guid}/members",
            json=load_mock_dict(f"v1/groups/{group_guid}/members.json"),
        )
        responses.get(
            "https://connect.example/__api__/v1/groups/empty-group-guid/members",
            json=load_mock_dict("v1/groups/empty-group-guid/members.json"),
        )

        client = Client("https://connect.example/", "12345")
        user = client.users.find(user_guid)

        groups = user.groups
        assert len(groups) == 1
        assert groups[0]["name"] == "Friends"
        assert mock_groups.call_count == 1

        assert len(user.groups) == 1
        assert mock_groups.call_count == 2

    @responses.activate
    def test_groups_add(self):
        group_guid = "new-group-guid"
        user_guid = "user-guid"
        responses.get(
            f"https://connect.example/__api__/v1/groups/{group_guid}",
            json={"guid": group_guid},
        )
        mock_add = responses.post(
            f"https://connect.example/__api__/v1/groups/{group_guid}/members",
            json=[],
            match=[matchers.json_params_matcher({"user_guid": user_guid})],
        )
        responses.get(
            f"https://connect.example/__api__/v1/users/{user_guid}",
            json={"guid": user_guid, "username": "bob"},
        )

        client = Client("https://connect.example/", "12345")

        user = client.users.find(user_guid)
        new_group = Group(client._ctx, guid=group_guid)
        # Add via Group
        user.groups.add(new_group)
        # Add via guid
        user.groups.add(new_group["guid"])
        assert mock_add.call_count == 2

        with pytest.raises(ValueError):
            user.groups.add("")
        with pytest.raises(TypeError):
            user.groups.add(42)  # pyright: ignore[reportArgumentType]

    @responses.activate
    def test_groups_remove(self):
        group_guid = "new-group-guid"
        user_guid = "user-guid"
        responses.get(
            f"https://connect.example/__api__/v1/groups/{group_guid}",
            json={"guid": group_guid},
        )
        mock_remove = responses.delete(
            f"https://connect.example/__api__/v1/groups/{group_guid}/members/{user_guid}",
            json=[],
        )
        responses.get(
            f"https://connect.example/__api__/v1/users/{user_guid}",
            json={"guid": user_guid, "username": "bob"},
        )

        client = Client("https://connect.example/", "12345")

        user = client.users.find(user_guid)
        group = Group(client._ctx, guid=group_guid)

        # Remove via Group
        user.groups.remove(group)
        # Remove via guid
        user.groups.remove(group["guid"])
        assert mock_remove.call_count == 2

        with pytest.raises(ValueError):
            user.groups.remove("")


class TestUsers:
    @responses.activate
    def test_users_find(self):
        responses.get(
            "https://connect.example/__api__/v1/users/20a79ce3-6e87-4522-9faf-be24228800a4",
            json=load_mock("v1/users/20a79ce3-6e87-4522-9faf-be24228800a4.json"),
        )

        con = Client(api_key="12345", url="https://connect.example/")
        carlos = con.users.find("20a79ce3-6e87-4522-9faf-be24228800a4")
        assert carlos["username"] == "carlos12"
        assert carlos["first_name"] == "Carlos"
        assert carlos["created_time"] == "2019-09-09T15:24:32Z"

    @responses.activate
    def test_users_find_extra_fields(self):
        responses.get(
            "https://connect.example/__api__/v1/users/20a79ce3-6e87-4522-9faf-be24228800a4",
            json={
                "guid": "20a79ce3-6e87-4522-9faf-be24228800a4",
                "username": "carlos12",
                "some_new_field": "some_new_value",
            },
        )

        con = Client(api_key="12345", url="https://connect.example/")
        carlos = con.users.find("20a79ce3-6e87-4522-9faf-be24228800a4")
        assert carlos["username"] == "carlos12"
        assert carlos["some_new_field"] == "some_new_value"

    @responses.activate
    def test_user_update(self):
        responses.get(
            "https://connect.example/__api__/v1/users/20a79ce3-6e87-4522-9faf-be24228800a4",
            json=load_mock("v1/users/20a79ce3-6e87-4522-9faf-be24228800a4.json"),
        )
        patch_request = responses.put(
            "https://connect.example/__api__/v1/users/20a79ce3-6e87-4522-9faf-be24228800a4",
            match=[responses.matchers.json_params_matcher({"first_name": "Carlitos"})],
            json={"first_name": "Carlitos"},
        )

        con = Client(api_key="12345", url="https://connect.example/")
        carlos = con.users.find("20a79ce3-6e87-4522-9faf-be24228800a4")

        assert patch_request.call_count == 0
        assert carlos["first_name"] == "Carlos"

        carlos.update(first_name="Carlitos")

        assert patch_request.call_count == 1
        assert carlos["first_name"] == "Carlitos"

    @responses.activate
    def test_user_update_server_error(self):
        responses.get(
            "https://connect.example/__api__/v1/users/20a79ce3-6e87-4522-9faf-be24228800a4",
            json=load_mock("v1/users/20a79ce3-6e87-4522-9faf-be24228800a4.json"),
        )
        responses.put(
            "https://connect.example/__api__/v1/users/20a79ce3-6e87-4522-9faf-be24228800a4",
            status=500,
        )

        con = Client(api_key="12345", url="https://connect.example/")
        carlos = con.users.find("20a79ce3-6e87-4522-9faf-be24228800a4")
        with pytest.raises(requests.HTTPError, match="500 Server Error"):
            carlos.update(first_name="Carlitos")

    @responses.activate
    def test_user_has_no_attribute_access(self):
        responses.get(
            "https://connect.example/__api__/v1/users/20a79ce3-6e87-4522-9faf-be24228800a4",
            json=load_mock("v1/users/20a79ce3-6e87-4522-9faf-be24228800a4.json"),
        )

        con = Client(api_key="12345", url="https://connect.example/")
        carlos = con.users.find("20a79ce3-6e87-4522-9faf-be24228800a4")
        assert not hasattr(carlos, "username")

    @responses.activate
    def test_create(self):
        attributes = {"username": "carlos12", "email": "carlos@connect.example"}
        mock_post = responses.post(
            "https://connect.example/__api__/v1/users",
            match=[matchers.json_params_matcher(attributes)],
            json=load_mock("v1/users/20a79ce3-6e87-4522-9faf-be24228800a4.json"),
        )
        mock_put = responses.put(
            "https://connect.example/__api__/v1/users/20a79ce3-6e87-4522-9faf-be24228800a4",
            json={"first_name": "Carlitos"},
        )

        con = Client(api_key="12345", url="https://connect.example/")
        carlos = con.users.create(username="carlos12", email="carlos@connect.example")
        assert mock_post.call_count == 1
        assert carlos["guid"] == "20a79ce3-6e87-4522-9faf-be24228800a4"

        carlos.update(first_name="Carlitos")
        assert mock_put.call_count == 1


def mock_user_pages(**params):
    return [
        responses.get(
            "https://connect.example/__api__/v1/users",
            match=[matchers.query_param_matcher({"page_size": 500, "page_number": n, **params})],
            json=load_mock(f"v1/users?page_number={n}&page_size=500.jsonc"),
        )
        for n in (1, 2)
    ]


class TestMe:
    @responses.activate
    def test_lock_and_update_address_the_user_by_guid(self):
        guid = "20a79ce3-6e87-4522-9faf-be24228800a4"
        mock_me = responses.get(
            "https://connect.example/__api__/v1/user",
            json=load_mock("v1/user.json"),
        )
        mock_lock = responses.post(
            f"https://connect.example/__api__/v1/users/{guid}/lock",
            match=[matchers.json_params_matcher({"locked": True})],
        )
        mock_put = responses.put(
            f"https://connect.example/__api__/v1/users/{guid}",
            match=[matchers.json_params_matcher({"first_name": "Carlitos"})],
            json={"first_name": "Carlitos"},
        )

        con = Client(api_key="12345", url="https://connect.example/")
        me = con.me
        assert me["guid"] == guid
        assert mock_me.call_count == 1

        me.update(first_name="Carlitos")
        assert mock_put.call_count == 1
        assert me["first_name"] == "Carlitos"

        me.lock(force=True)
        assert mock_lock.call_count == 1
        assert me["locked"]


class TestUsersSequence:
    @responses.activate
    def test_iterate_index_and_len(self):
        first_page, second_page = mock_user_pages()
        con = Client(api_key="12345", url="https://connect.example/")
        users = con.users
        assert len(users) == 3
        assert [user["username"] for user in users] == ["al", "robert", "carlos12"]
        assert users[0] == {
            "email": "alice@connect.example",
            "username": "al",
            "first_name": "Alice",
            "last_name": "User",
            "user_role": "publisher",
            "created_time": "2017-08-08T15:24:32Z",
            "updated_time": "2023-03-02T20:25:06Z",
            "active_time": "2018-05-09T16:58:45Z",
            "confirmed": True,
            "locked": False,
            "guid": "a01792e3-2e67-402e-99af-be04a48da074",
        }
        assert first_page.call_count == 1
        assert second_page.call_count == 1

        assert len(con.users) == 3
        assert first_page.call_count == 2

    @responses.activate
    def test_first_user_reads_one_page(self):
        first_page, second_page = mock_user_pages()
        con = Client(api_key="12345", url="https://connect.example/")
        assert con.users[0]["username"] == "al"
        assert first_page.call_count == 1
        assert second_page.call_count == 0

    @responses.activate
    def test_user_from_a_sequence_is_addressed_by_guid(self):
        mock_user_pages()
        mock_lock = responses.post(
            "https://connect.example/__api__/v1/users/a01792e3-2e67-402e-99af-be04a48da074/lock",
            match=[matchers.json_params_matcher({"locked": False})],
        )
        con = Client(api_key="12345", url="https://connect.example/")
        con.users[0].unlock()
        assert mock_lock.call_count == 1


class TestUsersFetch:
    @responses.activate
    def test_default(self):
        mock_user_pages()
        con = Client(api_key="12345", url="https://connect.example/")
        users = list(con.users.fetch())
        assert len(users) == 3
        assert users[0]["username"] == "al"

    @responses.activate
    def test_params(self):
        # validate input params are propagated to the query params
        first_page, second_page = mock_user_pages(key1="value1", key2="value2", key3="value3")
        con = Client(api_key="12345", url="https://connect.example/")
        users = con.users.fetch(key1="value1", key2="value2", key3="value3")  # pyright: ignore[reportCallIssue]
        assert len(list(users)) == 3
        assert first_page.call_count == 1
        assert second_page.call_count == 1

    @responses.activate
    def test_params_not_dict_like(self):
        con = Client(api_key="12345", url="https://connect.example/")
        not_dict_like = "string"
        with pytest.raises(TypeError):
            con.users.fetch(
                not_dict_like  # pyright: ignore[reportCallIssue]
            )


class TestUsersFindBy:
    @responses.activate
    def test_default(self):
        # validate first result returned
        first_page, second_page = mock_user_pages()
        con = Client(api_key="12345", url="https://connect.example/")
        user = con.users.find_by()
        assert user
        assert user["username"] == "al"
        assert first_page.call_count == 1
        assert second_page.call_count == 0

    @responses.activate
    def test_filters_are_sent_to_connect(self):
        first_page, _ = mock_user_pages(
            prefix="al", user_role="viewer|publisher", account_status="licensed"
        )
        con = Client(api_key="12345", url="https://connect.example/")
        user = con.users.find_by(
            prefix="al", user_role="viewer|publisher", account_status="licensed"
        )
        assert user
        assert user["username"] == "al"
        assert first_page.call_count == 1

    @responses.activate
    def test_fields_are_matched_and_not_sent(self):
        first_page, second_page = mock_user_pages(prefix="c")
        con = Client(api_key="12345", url="https://connect.example/")
        user = con.users.find_by(prefix="c", username="carlos12")
        assert user
        assert user["guid"] == "20a79ce3-6e87-4522-9faf-be24228800a4"
        assert first_page.call_count == 1
        assert second_page.call_count == 1

    @responses.activate
    def test_no_match(self):
        mock_user_pages()
        con = Client(api_key="12345", url="https://connect.example/")
        assert con.users.find_by(username="nobody") is None

    @responses.activate
    def test_empty_results(self):
        responses.get(
            "https://connect.example/__api__/v1/users",
            json={"total": 0, "current_page": 1, "results": []},
        )

        con = Client(api_key="12345", url="https://connect.example/")
        user = con.users.find_by()
        assert user is None
