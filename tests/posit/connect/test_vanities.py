import responses
from responses.matchers import json_params_matcher, query_param_matcher

from posit import connect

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
    return client.content.get(CONTENT_GUID)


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
    def test_vanity_getter_returns_path(self):
        mock_get = responses.get(VANITY_URL, json=VANITY)

        c = connect.Client("https://connect.example", "12345")
        content = content_item(c)

        assert content.vanity == "/my-dashboard/"
        assert content.vanity == "/my-dashboard/"
        assert mock_get.call_count == 1

    @responses.activate
    def test_vanity_getter_returns_none_when_missing(self):
        responses.get(VANITY_URL, status=404, json={"code": 4, "error": "Not found"})

        c = connect.Client("https://connect.example", "12345")
        content = content_item(c)

        assert content.vanity is None

    @responses.activate
    def test_vanity_setter(self):
        mock_put = responses.put(
            VANITY_URL,
            json=VANITY,
            match=[json_params_matcher({"path": "my-dashboard"})],
        )

        c = connect.Client("https://connect.example", "12345")
        content = content_item(c)
        content.vanity = "my-dashboard"

        assert content.vanity == "/my-dashboard/"
        assert mock_put.call_count == 1

    @responses.activate
    def test_vanity_deleter(self):
        mock_get = responses.get(VANITY_URL, json=VANITY)
        mock_delete = responses.delete(VANITY_URL)

        c = connect.Client("https://connect.example", "12345")
        content = content_item(c)
        del content.vanity

        assert mock_delete.call_count == 1

        # The cached vanity is dropped, so the next read asks Connect again.
        assert content.vanity == "/my-dashboard/"
        assert mock_get.call_count == 2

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
    def test_find_vanity(self):
        mock_get = responses.get(VANITY_URL, json=VANITY)
        mock_delete = responses.delete(VANITY_URL)

        c = connect.Client("https://connect.example", "12345")
        vanity = content_item(c).find_vanity()

        assert vanity == VANITY
        assert mock_get.call_count == 1

        vanity.destroy()
        assert mock_delete.call_count == 1
