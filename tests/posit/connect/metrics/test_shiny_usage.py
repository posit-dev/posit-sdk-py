import responses
from responses import matchers

from posit import connect

from ..api import load_mock

NEXT = "23948901087"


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


PATH = "v1/instrumentation/shiny/usage"


class TestShinyUsageFields:
    @responses.activate
    def test(self):
        mock_pages(PATH)
        c = connect.Client("https://connect.example", "12345")

        event = c.metrics.shiny_usage[0]

        assert event["content_guid"] == "bd1d2285-6c80-49af-8a83-a200effe3cb3"
        assert event["user_guid"] == "08e3a41d-1f8e-47f2-8855-f05ea3b0d4b2"
        assert event["started"] == "2018-09-15T18:00:00-05:00"
        assert event["ended"] == "2018-09-15T18:01:00-05:00"
        assert event["data_version"] == 1

    @responses.activate
    def test_no_attribute_access(self):
        mock_pages(PATH)
        c = connect.Client("https://connect.example", "12345")

        event = c.metrics.shiny_usage[0]

        assert not hasattr(event, "content_guid")


class TestShinyUsageRead:
    @responses.activate
    def test_reads_every_page_once(self):
        mock_get = mock_pages(PATH)
        c = connect.Client("https://connect.example", "12345")

        events = c.metrics.shiny_usage

        assert len(events) == 1
        assert len(list(events)) == 1
        assert mock_get[0].call_count == 1
        assert mock_get[1].call_count == 1

    @responses.activate
    def test_first_costs_one_page(self):
        mock_get = mock_pages(PATH)
        c = connect.Client("https://connect.example", "12345")

        event = c.metrics.shiny_usage[0]

        assert mock_get[0].call_count == 1
        assert mock_get[1].call_count == 0
        assert event["content_guid"] == "bd1d2285-6c80-49af-8a83-a200effe3cb3"

    @responses.activate
    def test_obtaining_the_sequence_again_asks_again(self):
        mock_get = mock_pages(PATH)
        c = connect.Client("https://connect.example", "12345")

        c.metrics.shiny_usage[0]
        c.metrics.shiny_usage[0]

        assert mock_get[0].call_count == 2


class TestShinyUsageFetch:
    @responses.activate
    def test(self):
        mock_get = mock_pages(PATH)
        c = connect.Client("https://connect.example", "12345")

        events = list(c.metrics.shiny_usage.fetch())

        assert mock_get[0].call_count == 1
        assert mock_get[1].call_count == 1
        assert len(events) == 1

    @responses.activate
    def test_conditions(self):
        mock_get = responses.get(
            f"https://connect.example/__api__/{PATH}",
            json=load_mock(f"{PATH}?limit=500&next={NEXT}.json"),
            match=[
                matchers.query_param_matcher(
                    {
                        "content_guid": "bd1d2285-6c80-49af-8a83-a200effe3cb3",
                        "min_data_version": 1,
                        "from": "2018-09-15T00:00:00Z",
                        "to": "2018-09-16T00:00:00Z",
                        "limit": 500,
                    }
                )
            ],
        )
        c = connect.Client("https://connect.example", "12345")

        events = list(
            c.metrics.shiny_usage.fetch(
                content_guid="bd1d2285-6c80-49af-8a83-a200effe3cb3",
                min_data_version=1,
                start="2018-09-15T00:00:00Z",
                end="2018-09-16T00:00:00Z",
            )
        )

        assert mock_get.call_count == 1
        assert events == []


class TestShinyUsageFindBy:
    @responses.activate
    def test(self):
        url = f"https://connect.example/__api__/{PATH}"
        mock_get = [
            responses.get(
                url,
                json=load_mock(f"{PATH}?limit=500.json"),
                match=[
                    matchers.query_param_matcher(
                        {"ended": "2018-09-15T18:01:00-05:00", "limit": 500}
                    )
                ],
            ),
            responses.get(
                url,
                json=load_mock(f"{PATH}?limit=500&next={NEXT}.json"),
                match=[
                    matchers.query_param_matcher(
                        {"ended": "2018-09-15T18:01:00-05:00", "next": NEXT, "limit": 500}
                    )
                ],
            ),
        ]
        c = connect.Client("https://connect.example", "12345")

        event = c.metrics.shiny_usage.find_by(ended="2018-09-15T18:01:00-05:00")

        assert mock_get[0].call_count == 1
        assert mock_get[1].call_count == 0
        assert event
        assert event["content_guid"] == "bd1d2285-6c80-49af-8a83-a200effe3cb3"

    @responses.activate
    def test_none(self):
        mock_get = responses.get(
            f"https://connect.example/__api__/{PATH}",
            json=load_mock(f"{PATH}?limit=500&next={NEXT}.json"),
        )
        c = connect.Client("https://connect.example", "12345")

        event = c.metrics.shiny_usage.find_by(content_guid="not-found")

        assert mock_get.call_count == 1
        assert event is None
