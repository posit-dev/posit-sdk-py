import pytest
import responses
from responses import matchers

from posit.connect.client import Client
from posit.connect.variants import Variants

from .api import load_mock

GUID = "f2f37341-e21d-3d80-c698-a935ad614066"
VARIANTS_URL = f"https://connect.example.com/__api__/applications/{GUID}/variants"
VARIANT_URL = "https://connect.example.com/__api__/variants/6627"


@pytest.fixture
def client():
    # The context only holds a weak reference, so the client must outlive the test body.
    return Client("https://connect.example.com", "12345")


def _content(client: Client):
    responses.get(
        f"https://connect.example.com/__api__/v1/content/{GUID}",
        json=load_mock(f"v1/content/{GUID}.json"),
    )
    return client.content.find(GUID)


def _variants(client):
    # Variants are private to the content item, so its public type does not declare them.
    return _content(client)._variants  # pyright: ignore[reportAttributeAccessIssue]


def _mock_variants():
    return responses.get(VARIANTS_URL, json=load_mock(f"applications/{GUID}/variants.json"))


class TestVariants:
    @responses.activate
    def test_is_a_sequence_of_variants(self, client):
        get_variants = _mock_variants()

        variants = _variants(client)

        assert isinstance(variants, Variants)
        assert len(variants) == 1
        assert variants[0]["id"] == 6627
        assert [variant["name"] for variant in variants] == ["default"]
        assert get_variants.call_count == 1

    @responses.activate
    def test_each_access_reads_again(self, client):
        get_variants = _mock_variants()
        assert len(_variants(client)) == 1
        assert len(_variants(client)) == 1

        assert get_variants.call_count == 2

    @responses.activate
    def test_no_variants(self, client):
        responses.get(VARIANTS_URL, body="null", content_type="application/json")

        assert list(_variants(client)) == []

    @responses.activate
    def test_fetch(self, client):
        get_variants = _mock_variants()

        variants = list(_variants(client).fetch())

        assert [variant["id"] for variant in variants] == [6627]
        assert get_variants.call_count == 1

    @responses.activate
    def test_find(self, client):
        variant_json = load_mock(f"applications/{GUID}/variants.json")[0]
        get_variant = responses.get(VARIANT_URL, json=variant_json)

        variant = _variants(client).find(6627)

        assert variant["key"] == "txvRW8SG"
        assert get_variant.call_count == 1

    @responses.activate
    def test_find_by(self, client):
        get_variants = responses.get(
            VARIANTS_URL,
            json=load_mock(f"applications/{GUID}/variants.json"),
            match=[matchers.query_param_matcher({})],
        )
        variants = _variants(client)

        found = variants.find_by(is_default=True)
        assert found is not None
        assert found["id"] == 6627
        assert variants.find_by(name="other") is None
        assert get_variants.call_count == 2


class TestVariantRender:
    @responses.activate
    def test(self, client):
        _mock_variants()
        post_render = responses.post(
            f"{VARIANT_URL}/render", json=load_mock("variants/6627/render.json")
        )

        task = _variants(client)[0].render()

        assert task["id"] == "jXhOhdm5OOSkGhJw"
        assert task.is_finished
        assert post_render.call_count == 1


class TestVariantSchedules:
    @responses.activate
    def test(self, client):
        _mock_variants()
        get_schedules = responses.get(
            f"{VARIANT_URL}/schedules", json=load_mock("variants/6627/schedules.json")
        )
        variant = _variants(client)[0]

        with pytest.warns(FutureWarning, match="experimental"):
            schedules = variant.schedules

        assert schedules[0]["variant_id"] == 6627
        assert get_schedules.call_count == 1


class TestVariantSendMail:
    @pytest.mark.parametrize(
        ("to", "expected_email"),
        [
            ("me", "me"),
            ("collaborators", "collaborators"),
            ("collaborators_viewers", "collaborators_viewers"),
            (None, "me"),  # default value
        ],
    )
    @responses.activate
    def test_basic_send_mail(self, client, to, expected_email):
        _mock_variants()
        mock_post = responses.post(
            f"{VARIANT_URL}/sender",
            match=[
                matchers.query_param_matcher({"email": expected_email, "rendering_id": 3055012})
            ],
            body="",
            status=200,
        )
        variant = _variants(client)[0]

        kwargs = {} if to is None else {"to": to}
        with pytest.warns(FutureWarning, match="send_mail.*experimental"):
            result = variant.send_mail(**kwargs)

        assert result is None
        assert mock_post.call_count == 1
