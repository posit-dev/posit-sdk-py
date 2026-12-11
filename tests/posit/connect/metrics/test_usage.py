import responses
from responses import matchers

from posit import connect

from ..api import load_mock

NEXT = "23948901087"
VISITS = "v1/instrumentation/content/visits"
SHINY_USAGE = "v1/instrumentation/shiny/usage"


def mock_pages(path: str):
    """Mock an endpoint's two pages: one result, then an empty last page."""
    url = f"https://connect.example/__api__/{path}"
    return [
        responses.get(
            url,
            json=load_mock(f"{path}?limit=500.json"),
            match=[matchers.query_param_matcher({"limit": 500})],
        ),
        responses.get(
            url,
            json=load_mock(f"{path}?limit=500&next={NEXT}.json"),
            match=[matchers.query_param_matcher({"next": NEXT, "limit": 500})],
        ),
    ]


class TestUsageFields:
    @responses.activate
    def test_from_visit(self):
        mock_pages(VISITS)
        mock_pages(SHINY_USAGE)
        c = connect.Client("https://connect.example", "12345")

        event = c.metrics.usage[0]

        assert dict(event) == {
            "content_guid": "bd1d2285-6c80-49af-8a83-a200effe3cb3",
            "user_guid": "08e3a41d-1f8e-47f2-8855-f05ea3b0d4b2",
            "variant_key": "HidI2Kwq",
            "rendering_id": 7,
            "bundle_id": 33,
            "started": "2018-09-15T18:00:00-05:00",
            "ended": "2018-09-15T18:00:00-05:00",
            "data_version": 1,
            "path": "/logs",
        }

    @responses.activate
    def test_from_shiny_usage(self):
        mock_pages(VISITS)
        mock_pages(SHINY_USAGE)
        c = connect.Client("https://connect.example", "12345")

        event = c.metrics.usage[1]

        assert dict(event) == {
            "content_guid": "bd1d2285-6c80-49af-8a83-a200effe3cb3",
            "user_guid": "08e3a41d-1f8e-47f2-8855-f05ea3b0d4b2",
            "variant_key": None,
            "rendering_id": None,
            "bundle_id": None,
            "started": "2018-09-15T18:00:00-05:00",
            "ended": "2018-09-15T18:01:00-05:00",
            "data_version": 1,
            "path": None,
        }

    @responses.activate
    def test_from_visit_without_path(self):
        visit = {
            "content_guid": "bd1d2285-6c80-49af-8a83-a200effe3cb3",
            "user_guid": "08e3a41d-1f8e-47f2-8855-f05ea3b0d4b2",
            "variant_key": "HidI2Kwq",
            "rendering_id": 7,
            "bundle_id": 33,
            "time": "2018-09-15T18:00:00-05:00",
            "data_version": 1,
        }
        responses.get(
            f"https://connect.example/__api__/{VISITS}",
            json={"paging": {}, "results": [visit]},
        )
        c = connect.Client("https://connect.example", "12345")

        event = c.metrics.usage[0]

        assert event["path"] is None

    @responses.activate
    def test_no_attribute_access(self):
        mock_pages(VISITS)
        c = connect.Client("https://connect.example", "12345")

        event = c.metrics.usage[0]

        assert not hasattr(event, "content_guid")


class TestUsageRead:
    @responses.activate
    def test_reads_every_page_once(self):
        mock_get = mock_pages(VISITS) + mock_pages(SHINY_USAGE)
        c = connect.Client("https://connect.example", "12345")

        events = c.metrics.usage

        assert len(events) == 2
        assert len(list(events)) == 2
        assert [mock.call_count for mock in mock_get] == [1, 1, 1, 1]

    @responses.activate
    def test_first_costs_one_page(self):
        mock_get = mock_pages(VISITS) + mock_pages(SHINY_USAGE)
        c = connect.Client("https://connect.example", "12345")

        event = c.metrics.usage[0]

        assert [mock.call_count for mock in mock_get] == [1, 0, 0, 0]
        assert event["content_guid"] == "bd1d2285-6c80-49af-8a83-a200effe3cb3"

    @responses.activate
    def test_obtaining_the_sequence_again_asks_again(self):
        mock_get = mock_pages(VISITS) + mock_pages(SHINY_USAGE)
        c = connect.Client("https://connect.example", "12345")

        c.metrics.usage[0]
        c.metrics.usage[0]

        assert mock_get[0].call_count == 2


class TestUsageFetch:
    @responses.activate
    def test(self):
        mock_get = mock_pages(VISITS) + mock_pages(SHINY_USAGE)
        c = connect.Client("https://connect.example", "12345")

        events = list(c.metrics.usage.fetch())

        assert [mock.call_count for mock in mock_get] == [1, 1, 1, 1]
        assert len(events) == 2

    @responses.activate
    def test_conditions(self):
        match = [
            matchers.query_param_matcher(
                {
                    "content_guid": "bd1d2285-6c80-49af-8a83-a200effe3cb3",
                    "min_data_version": 1,
                    "from": "2018-09-15T00:00:00Z",
                    "to": "2018-09-16T00:00:00Z",
                    "limit": 500,
                }
            )
        ]
        mock_get = [
            responses.get(
                f"https://connect.example/__api__/{path}",
                json=load_mock(f"{path}?limit=500&next={NEXT}.json"),
                match=match,
            )
            for path in (VISITS, SHINY_USAGE)
        ]
        c = connect.Client("https://connect.example", "12345")

        events = list(
            c.metrics.usage.fetch(
                content_guid="bd1d2285-6c80-49af-8a83-a200effe3cb3",
                min_data_version=1,
                start="2018-09-15T00:00:00Z",
                end="2018-09-16T00:00:00Z",
            )
        )

        assert [mock.call_count for mock in mock_get] == [1, 1]
        assert events == []


class TestUsageFindBy:
    @responses.activate
    def test(self):
        mock_get = mock_pages(VISITS) + mock_pages(SHINY_USAGE)
        c = connect.Client("https://connect.example", "12345")

        event = c.metrics.usage.find_by()

        assert [mock.call_count for mock in mock_get] == [1, 0, 0, 0]
        assert event
        assert event["path"] == "/logs"

    @responses.activate
    def test_matches_shiny_usage(self):
        visits = "https://connect.example/__api__/" + VISITS
        shiny_usage = "https://connect.example/__api__/" + SHINY_USAGE
        ended = {"ended": "2018-09-15T18:01:00-05:00", "limit": 500}
        mock_get = [
            responses.get(
                visits,
                json=load_mock(f"{VISITS}?limit=500&next={NEXT}.json"),
                match=[matchers.query_param_matcher(ended)],
            ),
            responses.get(
                shiny_usage,
                json=load_mock(f"{SHINY_USAGE}?limit=500.json"),
                match=[matchers.query_param_matcher(ended)],
            ),
        ]
        c = connect.Client("https://connect.example", "12345")

        event = c.metrics.usage.find_by(ended="2018-09-15T18:01:00-05:00")

        assert [mock.call_count for mock in mock_get] == [1, 1]
        assert event
        assert event["path"] is None

    @responses.activate
    def test_none(self):
        mock_get = [
            responses.get(
                f"https://connect.example/__api__/{path}",
                json=load_mock(f"{path}?limit=500&next={NEXT}.json"),
            )
            for path in (VISITS, SHINY_USAGE)
        ]
        c = connect.Client("https://connect.example", "12345")

        event = c.metrics.usage.find_by(content_guid="not-found")

        assert [mock.call_count for mock in mock_get] == [1, 1]
        assert event is None
