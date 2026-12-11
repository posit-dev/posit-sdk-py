import pytest
import responses
from responses import matchers

from posit.connect.client import Client
from posit.connect.content import ContentItem

from .api import load_mock_dict, load_mock_list


class TestTags:
    @responses.activate
    def test_find_all_tags(self):
        """Check GET /v1/tags"""
        # behavior
        mock_get_tags = responses.get(
            "https://connect.example/__api__/v1/tags",
            json=load_mock_list("v1/tags.json"),
        )

        # setup
        client = Client(api_key="12345", url="https://connect.example")

        # invoke
        tags = client.tags

        # assert
        assert len(tags) == 28
        assert mock_get_tags.call_count == 1

        for tag in tags:
            assert tag["id"]

    @responses.activate
    def test_find_tags_by_name(self):
        """Check GET /v1/tags?name=tag_name"""
        # behavior
        mock_get_tags = responses.get(
            "https://connect.example/__api__/v1/tags?name=academy",
            json=load_mock_list("v1/tags?name=academy.json"),
            match=[matchers.query_param_matcher({"name": "academy"})],
        )

        # setup
        client = Client(api_key="12345", url="https://connect.example")

        # invoke
        tags = list(client.tags.fetch(name="academy"))

        # assert
        assert mock_get_tags.call_count == 1
        assert len(tags) == 1

        for tag in tags:
            assert tag["id"]

    @responses.activate
    def test_find_tags_by_parent(self):
        """Check GET /v1/tags?parent_id=3"""
        # behavior
        mock_get_tags = responses.get(
            "https://connect.example/__api__/v1/tags?parent_id=3",
            json=load_mock_list("v1/tags?parent_id=3.json"),
            match=[matchers.query_param_matcher({"parent_id": "3"})],
        )
        responses.get(
            "https://connect.example/__api__/v1/tags/3",
            json=load_mock_dict("v1/tags/3.json"),
        )

        # setup
        client = Client(api_key="12345", url="https://connect.example")

        # invoke
        by_str_tags = list(client.tags.fetch(parent_id="3"))
        parent_tag = client.tags.find("3")
        by_tag_tags = list(client.tags.fetch(parent=parent_tag))

        # assert
        assert mock_get_tags.call_count == 2
        assert len(by_str_tags) == 7
        assert len(by_tag_tags) == 7

    @responses.activate
    def test_get(self):
        # behavior
        mock_get_tag = responses.get(
            "https://connect.example/__api__/v1/tags/33",
            json=load_mock_dict("v1/tags/33.json"),
        )

        # setup
        client = Client(api_key="12345", url="https://connect.example")

        # invoke
        tag = client.tags.find("33")

        # assert
        assert mock_get_tag.call_count == 1
        assert tag["id"] == "33"

    @responses.activate
    def test_create_tag(self):
        # behavior
        mock_create_tag = responses.post(
            "https://connect.example/__api__/v1/tags",
            json=load_mock_dict("v1/tags/33.json"),
            match=[matchers.json_params_matcher({"name": "academy", "parent_id": "3"})],
        )
        responses.get(
            "https://connect.example/__api__/v1/tags/3",
            json=load_mock_dict("v1/tags/3.json"),
        )

        # setup
        client = Client(api_key="12345", url="https://connect.example")

        tag = client.tags.find("3")

        # invoke
        academy_tag_parent_id = client.tags.create(name="academy", parent_id=tag["id"])
        academy_tag_parent_tag = client.tags.create(name="academy", parent=tag)

        with pytest.raises(TypeError):
            client.tags.create(
                name="academy",
                parent="not a tag",  # pyright: ignore[reportArgumentType]
            )
        with pytest.raises(ValueError):
            client.tags.create(  # pyright: ignore[reportCallIssue]
                name="academy",
                parent=tag,
                parent_id="asdf",
            )

        # assert
        assert mock_create_tag.call_count == 2

        assert academy_tag_parent_id["id"] == "33"
        assert academy_tag_parent_tag["id"] == "33"

    @responses.activate
    def test_find_rejects_invalid_identifier(self):
        client = Client(api_key="12345", url="https://connect.example")

        with pytest.raises(ValueError):
            client.tags.find("")
        with pytest.raises(TypeError):
            client.tags.find(33)  # pyright: ignore[reportArgumentType]

    @responses.activate
    def test_find_by(self):
        mock_get_tags = responses.get(
            "https://connect.example/__api__/v1/tags",
            json=load_mock_list("v1/tags?parent_id=3.json"),
            match=[matchers.query_param_matcher({"name": "academy", "parent_id": "3"})],
        )
        responses.get(
            "https://connect.example/__api__/v1/tags/3",
            json=load_mock_dict("v1/tags/3.json"),
        )

        client = Client(api_key="12345", url="https://connect.example")
        parent_tag = client.tags.find("3")

        tag = client.tags.find_by(name="academy", parent=parent_tag)

        assert mock_get_tags.call_count == 1
        assert tag is not None
        assert tag["name"] == "academy"
        assert tag["parent_id"] == "3"

    @responses.activate
    def test_fetches_once_per_sequence(self):
        mock_get_tags = responses.get(
            "https://connect.example/__api__/v1/tags",
            json=load_mock_list("v1/tags.json"),
        )

        client = Client(api_key="12345", url="https://connect.example")

        tags = client.tags
        assert len(tags) == 28
        assert tags[0]["id"]
        assert len(list(tags)) == 28
        assert mock_get_tags.call_count == 1

        assert len(client.tags) == 28
        assert mock_get_tags.call_count == 2


class TestTag:
    @responses.activate
    def test_parent(self):
        # behavior
        mock_get_3_tag = responses.get(
            "https://connect.example/__api__/v1/tags/3",
            json=load_mock_dict("v1/tags/3.json"),
        )
        mock_get_33_tag = responses.get(
            "https://connect.example/__api__/v1/tags/33",
            json=load_mock_dict("v1/tags/33.json"),
        )

        # setup
        client = Client(api_key="12345", url="https://connect.example")

        # invoke
        tag = client.tags.find("33")
        parent_tag = tag.parent

        assert parent_tag is not None
        assert parent_tag["id"] == "3"
        parent_parent_tag = parent_tag.parent

        # assert
        assert mock_get_3_tag.call_count == 1
        assert mock_get_33_tag.call_count == 1

        assert parent_parent_tag is None

    @responses.activate
    def test_children(self):
        # behavior
        mock_get_3_tag = responses.get(
            "https://connect.example/__api__/v1/tags/3",
            json=load_mock_dict("v1/tags/3.json"),
        )
        mock_parent_3_tags = responses.get(
            "https://connect.example/__api__/v1/tags",
            json=load_mock_list("v1/tags?parent_id=3.json"),
            match=[matchers.query_param_matcher({"parent_id": "3"})],
        )

        # setup
        client = Client(api_key="12345", url="https://connect.example")

        # invoke
        tag = client.tags.find("3")
        tag_children = list(tag.children)

        # assert
        assert mock_get_3_tag.call_count == 1
        assert mock_parent_3_tags.call_count == 1

        assert len(tag_children) == 7

        for tag_child in tag_children:
            assert tag_child["id"]

    @responses.activate
    def test_tree_sequences_are_read_only(self):
        responses.get(
            "https://connect.example/__api__/v1/tags/3",
            json=load_mock_dict("v1/tags/3.json"),
        )

        client = Client(api_key="12345", url="https://connect.example")
        tag = client.tags.find("3")

        for sequence in (tag.children, tag.descendants, tag.content):
            for name in ("create", "fetch", "find", "find_by"):
                assert not hasattr(sequence, name)

    @responses.activate
    def test_descendants(self):
        # behavior
        mock_get_3_tag = responses.get(
            "https://connect.example/__api__/v1/tags/3",
            json=load_mock_dict("v1/tags/3.json"),
        )
        mock_all_tags = responses.get(
            "https://connect.example/__api__/v1/tags",
            json=load_mock_list("v1/tags.json"),
        )

        # setup
        client = Client(api_key="12345", url="https://connect.example")

        # invoke
        tag = client.tags.find("3")
        tag_children = list(tag.descendants)

        # assert
        assert mock_get_3_tag.call_count == 1
        assert mock_all_tags.call_count == 1

        assert len(tag_children) == 21

        for tag_child in tag_children:
            assert tag_child["id"]

    @responses.activate
    def test_content_with_tag(self):
        # behavior
        mock_get_3_tag = responses.get(
            "https://connect.example/__api__/v1/tags/3/content",
            json=load_mock_list("v1/tags/3/content.json"),
        )
        mock_get_33_tag = responses.get(
            "https://connect.example/__api__/v1/tags/33/content",
            json=load_mock_list("v1/tags/33/content.json"),
        )

        responses.get(
            "https://connect.example/__api__/v1/tags/3",
            json=load_mock_dict("v1/tags/3.json"),
        )
        responses.get(
            "https://connect.example/__api__/v1/tags/33",
            json=load_mock_dict("v1/tags/33.json"),
        )

        # setup
        client = Client(api_key="12345", url="https://connect.example")
        tag3 = client.tags.find("3")
        tag33 = client.tags.find("33")

        # invoke
        tag3_content_items = list(tag3.content)
        tag33_content_items = list(tag33.content)

        # assert
        assert mock_get_3_tag.call_count == 1
        assert mock_get_33_tag.call_count == 1
        assert len(tag3_content_items) == 0
        assert len(tag33_content_items) == 5

        for content_item in tag33_content_items:
            assert isinstance(content_item, ContentItem)

    @responses.activate
    def test_destroy(self):
        # behavior
        mock_29_tag = responses.get(
            "https://connect.example/__api__/v1/tags/29",
            json=load_mock_dict("v1/tags/29.json"),
        )
        mock_29_destroy = responses.delete(
            "https://connect.example/__api__/v1/tags/29",
            json={},  # empty response
        )

        # setup
        client = Client(api_key="12345", url="https://connect.example")

        # invoke
        tag29 = client.tags.find("29")
        tag29.destroy()

        # assert
        assert mock_29_tag.call_count == 1
        assert mock_29_destroy.call_count == 1

    @responses.activate
    def test_update(self):
        # behavior
        mock_get_33_tag = responses.get(
            "https://connect.example/__api__/v1/tags/33",
            json=load_mock_dict("v1/tags/33.json"),
        )
        mock_update_33_tag = responses.patch(
            "https://connect.example/__api__/v1/tags/33",
            json=load_mock_dict("v1/tags/33-patched.json"),
        )
        responses.get(
            "https://connect.example/__api__/v1/tags/3",
            json=load_mock_dict("v1/tags/3.json"),
        )

        # setup
        client = Client(api_key="12345", url="https://connect.example")
        tag33 = client.tags.find("33")

        # invoke
        tag33.update(name="academy-updated", parent_id=None)
        tag33.update(name="academy-updated", parent=None)

        parent_tag = client.tags.find("3")
        tag33.update(name="academy-updated", parent=parent_tag)
        tag33.update(name="academy-updated", parent_id=parent_tag["id"])

        # assert
        assert mock_get_33_tag.call_count == 1
        assert mock_update_33_tag.call_count == 4

        assert tag33["name"] == "academy-updated"
        assert responses.calls[-1].request.body == b'{"name": "academy-updated", "parent_id": "3"}'


class TestContentItemTags:
    @responses.activate
    def test_find(self):
        # behavior
        content_item_guid = "f2f37341-e21d-3d80-c698-a935ad614066"
        mock_get = responses.get(
            f"https://connect.example/__api__/v1/content/{content_item_guid}",
            json=load_mock_dict(f"v1/content/{content_item_guid}.json"),
        )
        mock_tags_get = responses.get(
            f"https://connect.example/__api__/v1/content/{content_item_guid}/tags",
            json=load_mock_list(f"v1/content/{content_item_guid}/tags.json"),
        )

        # setup
        client = Client("https://connect.example", "12345")
        content_item = client.content.get(content_item_guid)

        # invoke
        tags = list(content_item.tags)

        # assert
        assert mock_get.call_count == 1
        assert mock_tags_get.call_count == 1
        assert len(tags) == 2

    @responses.activate
    def test_add(self):
        # behavior
        content_item_guid = "f2f37341-e21d-3d80-c698-a935ad614066"
        tag_id = "33"
        mock_content_item_get = responses.get(
            f"https://connect.example/__api__/v1/content/{content_item_guid}",
            json=load_mock_dict(f"v1/content/{content_item_guid}.json"),
        )
        mock_tag_get = responses.get(
            f"https://connect.example/__api__/v1/tags/{tag_id}",
            json=load_mock_dict(f"v1/tags/{tag_id}.json"),
        )
        mock_tags_add = responses.post(
            f"https://connect.example/__api__/v1/content/{content_item_guid}/tags",
            json={},  # empty response
        )

        # setup
        client = Client("https://connect.example", "12345")
        content_item = client.content.get(content_item_guid)

        sub_tag = client.tags.find("33")

        # invoke
        content_item.tags.add(sub_tag["id"])
        content_item.tags.add(sub_tag)

        with pytest.raises(TypeError):
            content_item.tags.add(
                123,  # pyright: ignore[reportArgumentType]
            )
        with pytest.raises(ValueError):
            content_item.tags.add("")

        # assert
        assert mock_content_item_get.call_count == 1
        assert mock_tag_get.call_count == 1
        assert mock_tags_add.call_count == 2

    @responses.activate
    def test_remove(self):
        # behavior
        content_item_guid = "f2f37341-e21d-3d80-c698-a935ad614066"
        tag_id = "33"
        mock_content_item_get = responses.get(
            f"https://connect.example/__api__/v1/content/{content_item_guid}",
            json=load_mock_dict(f"v1/content/{content_item_guid}.json"),
        )
        mock_tag_get = responses.get(
            f"https://connect.example/__api__/v1/tags/{tag_id}",
            json=load_mock_dict(f"v1/tags/{tag_id}.json"),
        )
        mock_tags_delete = responses.delete(
            f"https://connect.example/__api__/v1/content/{content_item_guid}/tags/{tag_id}",
            json={},  # empty response
        )

        # setup
        client = Client("https://connect.example", "12345")
        content_item = client.content.get(content_item_guid)

        sub_tag = client.tags.find("33")

        # invoke
        content_item.tags.remove(sub_tag["id"])
        content_item.tags.remove(sub_tag)

        with pytest.raises(TypeError):
            content_item.tags.remove(
                123,  # pyright: ignore[reportArgumentType]
            )
        with pytest.raises(ValueError):
            content_item.tags.remove("")

        # assert
        assert mock_content_item_get.call_count == 1
        assert mock_tag_get.call_count == 1
        assert mock_tags_delete.call_count == 2
