import time
from pathlib import Path

import pytest
import requests
from packaging import version

from posit import connect

from .. import CONNECT_VERSION

BUNDLE_PATH = (
    Path(__file__).parent
    / "../../../../resources/connect/bundles/example-quarto-minimal/bundle.tar.gz"
).resolve()

NO_SUCH_GUID = "5b6f05d1-1fea-480b-b8fa-51aec92fb587"
LONG_AGO = "2000-01-01T00:00:00Z"
LONG_AGO_NEXT_DAY = "2000-01-02T00:00:00Z"

USAGE_FIELDS = {
    "content_guid",
    "user_guid",
    "variant_key",
    "rendering_id",
    "bundle_id",
    "started",
    "ended",
    "data_version",
    "path",
}


@pytest.mark.skipif(
    CONNECT_VERSION <= version.parse("2023.01.1"),
    reason="Quarto not available, so no content can be rendered and visited",
)
class TestUsageMetrics:
    """Visits, shiny usage and the usage that combines them.

    The image has no Shiny runtime, so shiny usage is exercised against an
    empty history: the requests are real, the results are empty.
    """

    @classmethod
    def setup_class(cls):
        cls.client = connect.Client()
        cls.content = cls.client.content.create(name="usage-metrics")
        bundle = cls.content.bundles.create(str(BUNDLE_PATH))
        bundle.deploy().wait_for()
        cls.guid = cls.content["guid"]

        url = cls.client.content.find(cls.guid)["content_url"]
        requests.get(url, headers={"Authorization": f"Key {cls.client.cfg.api_key}"})

        # Connect records visits asynchronously.
        deadline = time.time() + 30
        while time.time() < deadline:
            if list(cls.client.metrics.visits.fetch(content_guid=cls.guid)):
                break
            time.sleep(0.5)

    @classmethod
    def teardown_class(cls):
        cls.content.destroy()

    # -- visits ---------------------------------------------------------------

    def test_visits(self):
        visits = self.client.metrics.visits
        assert self.guid in {visit["content_guid"] for visit in visits}

    def test_visits_by_content_guid(self):
        visits = list(self.client.metrics.visits.fetch(content_guid=self.guid))
        assert len(visits) > 0
        for visit in visits:
            assert visit["content_guid"] == self.guid
            assert visit["user_guid"] == self.client.me["guid"]
            assert visit["time"]
            assert visit["data_version"] >= 1
            assert visit["bundle_id"] is not None

    def test_visits_by_min_data_version(self):
        assert list(self.client.metrics.visits.fetch(content_guid=self.guid, min_data_version=1))
        assert (
            list(self.client.metrics.visits.fetch(content_guid=self.guid, min_data_version=99))
            == []
        )

    def test_visits_within_window(self):
        visits = list(
            self.client.metrics.visits.fetch(
                content_guid=self.guid, start=LONG_AGO, end=LONG_AGO_NEXT_DAY
            )
        )
        assert visits == []

    def test_visits_no_match(self):
        assert list(self.client.metrics.visits.fetch(content_guid=NO_SUCH_GUID)) == []

    def test_first_visit(self):
        visit = self.client.metrics.visits.find_by(content_guid=self.guid)
        assert visit is not None
        assert visit["content_guid"] == self.guid

    def test_first_visit_no_match(self):
        assert self.client.metrics.visits.find_by(content_guid=NO_SUCH_GUID) is None

    # -- shiny usage ----------------------------------------------------------

    def test_shiny_usage(self):
        assert list(self.client.metrics.shiny_usage) == []

    def test_shiny_usage_with_conditions(self):
        events = list(
            self.client.metrics.shiny_usage.fetch(
                content_guid=self.guid,
                min_data_version=1,
                start=LONG_AGO,
                end=LONG_AGO_NEXT_DAY,
            )
        )
        assert events == []

    def test_first_shiny_usage(self):
        assert self.client.metrics.shiny_usage.find_by() is None

    # -- usage ----------------------------------------------------------------

    def test_usage(self):
        events = self.client.metrics.usage
        assert self.guid in {event["content_guid"] for event in events}

    def test_usage_by_content_guid(self):
        events = list(self.client.metrics.usage.fetch(content_guid=self.guid))
        visits = list(self.client.metrics.visits.fetch(content_guid=self.guid))
        assert len(events) == len(visits)
        for index, visit in enumerate(visits):
            event = events[index]
            assert set(event.keys()) == USAGE_FIELDS
            assert event["content_guid"] == self.guid
            assert event["started"] == visit["time"]
            assert event["ended"] == visit["time"]
            assert event["path"] == visit.get("path")
            assert event["bundle_id"] == visit["bundle_id"]

    def test_usage_by_min_data_version(self):
        assert (
            list(self.client.metrics.usage.fetch(content_guid=self.guid, min_data_version=99))
            == []
        )

    def test_usage_within_window(self):
        events = list(
            self.client.metrics.usage.fetch(
                content_guid=self.guid, start=LONG_AGO, end=LONG_AGO_NEXT_DAY
            )
        )
        assert events == []

    def test_first_usage(self):
        event = self.client.metrics.usage.find_by(content_guid=self.guid)
        assert event is not None
        assert event["content_guid"] == self.guid

    def test_first_usage_no_match(self):
        assert self.client.metrics.usage.find_by(content_guid=NO_SUCH_GUID) is None

    # -- find by a field Connect does not filter on -----------------------------

    def test_find_by_user_guid(self):
        user_guid = self.client.me["guid"]
        visit = self.client.metrics.visits.find_by(user_guid=user_guid)
        assert visit is not None
        assert visit["user_guid"] == user_guid
        event = self.client.metrics.usage.find_by(user_guid=user_guid, path=visit.get("path"))
        assert event is not None
        assert event["user_guid"] == user_guid
        assert self.client.metrics.shiny_usage.find_by(user_guid=user_guid) is None
