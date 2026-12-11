import pytest
import responses
from responses.matchers import json_params_matcher, query_param_matcher

from posit import connect
from posit.connect.errors import ClientError

from .api import load_mock

BASE_URL = "https://connect.example/__api__"
CONTENT_GUID = "f2f37341-e21d-3d80-c698-a935ad614066"
VANITY_URL = f"{BASE_URL}/v1/content/{CONTENT_GUID}/vanity"
VANITY = {
    "content_guid": CONTENT_GUID,
    "path": "/my-dashboard/",
    "created_time": "2024-01-01T00:00:00Z",
}
OTHER_VANITY = {
    "content_guid": "8ce6eaca-60af-4c2f-93a0-f5f3cddf5ee5",
    "path": "/other/",
    "created_time": "2024-01-02T00:00:00Z",
}


def content_item(client: connect.Client):
    responses.get(
        f"{BASE_URL}/v1/content/{CONTENT_GUID}",
        json=load_mock(f"v1/content/{CONTENT_GUID}.json"),
        match=[query_param_matcher({"include": "owner,tags,vanity_url"})],
    )
    return client.content.find(CONTENT_GUID)


class TestVanities:
    @responses.activate
    def test_reading_sends_one_get_request(self):
        mock_get = responses.get(f"{BASE_URL}/v1/vanities", json=[VANITY, OTHER_VANITY])

        c = connect.Client("https://connect.example", "12345")
        vanities = c.vanities

        assert len(vanities) == 2
        assert vanities[0] == VANITY
        assert [vanity["path"] for vanity in vanities] == ["/my-dashboard/", "/other/"]
        assert mock_get.call_count == 1

        assert len(c.vanities) == 2
        assert mock_get.call_count == 2

    @responses.activate
    def test_fetch(self):
        mock_get = responses.get(f"{BASE_URL}/v1/vanities", json=[VANITY, OTHER_VANITY])

        c = connect.Client("https://connect.example", "12345")

        assert list(c.vanities.fetch()) == [VANITY, OTHER_VANITY]
        assert mock_get.call_count == 1

    @responses.activate
    def test_find_sends_get_request_to_the_content_item(self):
        mock_get = responses.get(VANITY_URL, json=VANITY)
        mock_delete = responses.delete(VANITY_URL)

        c = connect.Client("https://connect.example", "12345")
        vanity = c.vanities.find(CONTENT_GUID)

        assert vanity == VANITY
        assert mock_get.call_count == 1

        vanity.destroy()
        assert mock_delete.call_count == 1

    @responses.activate
    def test_find_by(self):
        mock_get = responses.get(
            f"{BASE_URL}/v1/vanities",
            json=[VANITY, OTHER_VANITY],
            match=[query_param_matcher({"path": "/other/"})],
        )
        responses.get(
            f"{BASE_URL}/v1/vanities",
            json=[VANITY, OTHER_VANITY],
            match=[query_param_matcher({"path": "/missing/"})],
        )

        c = connect.Client("https://connect.example", "12345")

        assert c.vanities.find_by(path="/other/") == OTHER_VANITY
        assert c.vanities.find_by(path="/missing/") is None
        assert mock_get.call_count == 1


class TestVanityDestroy:
    @responses.activate
    def test_destroy_sends_delete_request_to_the_content_item(self):
        responses.get(f"{BASE_URL}/v1/vanities", json=[VANITY, OTHER_VANITY])
        mock_delete = responses.delete(
            f"{BASE_URL}/v1/content/{OTHER_VANITY['content_guid']}/vanity"
        )

        c = connect.Client("https://connect.example", "12345")
        c.vanities[1].destroy()

        assert mock_delete.call_count == 1


class TestContentItemVanity:
    @responses.activate
    def test_vanity_returns_the_vanity(self):
        responses.get(VANITY_URL, json=VANITY)

        c = connect.Client("https://connect.example", "12345")
        vanity = content_item(c).vanity

        assert vanity == VANITY
        assert vanity is not None
        assert vanity["path"] == "/my-dashboard/"

    @responses.activate
    def test_vanity_asks_connect_on_every_access(self):
        mock_get = responses.get(VANITY_URL, json=VANITY)

        c = connect.Client("https://connect.example", "12345")
        content = content_item(c)
        content.vanity  # noqa: B018
        content.vanity  # noqa: B018

        assert mock_get.call_count == 2

    @responses.activate
    def test_vanity_is_none_when_missing(self):
        responses.get(VANITY_URL, status=404, json={"code": 4, "error": "Not found"})

        c = connect.Client("https://connect.example", "12345")
        content = content_item(c)

        assert content.vanity is None

    @responses.activate
    def test_vanity_raises_errors_other_than_not_found(self):
        responses.get(VANITY_URL, status=403, json={"code": 22, "error": "Forbidden"})

        c = connect.Client("https://connect.example", "12345")
        content = content_item(c)

        with pytest.raises(ClientError):
            content.vanity  # noqa: B018

    @responses.activate
    def test_vanity_destroy_sends_delete_request(self):
        responses.get(VANITY_URL, json=VANITY)
        mock_delete = responses.delete(VANITY_URL)

        c = connect.Client("https://connect.example", "12345")
        vanity = content_item(c).vanity
        assert vanity is not None
        vanity.destroy()

        assert mock_delete.call_count == 1

    @responses.activate
    def test_create_vanity(self):
        mock_put = responses.put(
            VANITY_URL,
            json=VANITY,
            match=[json_params_matcher({"path": "my-dashboard", "force": True})],
        )

        c = connect.Client("https://connect.example", "12345")
        vanity = content_item(c).create_vanity(path="my-dashboard", force=True)

        assert vanity == VANITY
        assert mock_put.call_count == 1

    @responses.activate
    def test_create_vanity_sends_only_the_path_by_default(self):
        mock_put = responses.put(
            VANITY_URL,
            json=VANITY,
            match=[json_params_matcher({"path": "my-dashboard"})],
        )

        c = connect.Client("https://connect.example", "12345")
        content_item(c).create_vanity(path="my-dashboard")

        assert mock_put.call_count == 1

    @pytest.mark.parametrize("removed", ["find_vanity", "reset_vanity"])
    @responses.activate
    def test_removed_methods_are_gone(self, removed):
        c = connect.Client("https://connect.example", "12345")

        assert not hasattr(content_item(c), removed)
