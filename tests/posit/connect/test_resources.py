import warnings
from unittest import mock
from unittest.mock import Mock

import pytest
import requests
import responses
from responses import matchers
from typing_extensions import Optional

from posit.connect.client import Client
from posit.connect.resources import (
    BaseResource,
    _contains_dict_key_values,
    _CursorPaginatedResourceSequence,
    _matches_exact,
    _matches_pattern,
)

from .api import load_mock

config = Mock()
session = Mock()


class FakeResource(BaseResource):
    @property
    def foo(self) -> Optional[str]:
        return self.get("foo")


class TestResource:
    def test_init(self):
        p = mock.Mock()
        k = "foo"
        v = "bar"
        d = {k: v}
        r = FakeResource(p, **d)
        assert r._ctx == p

    def test__getitem__(self):
        warnings.filterwarnings("ignore", category=FutureWarning)
        k = "foo"
        v = "bar"
        d = {k: v}
        r = FakeResource(mock.Mock(), **d)
        assert r.__getitem__(k) == d.__getitem__(k)
        assert r[k] == d[k]

    def test__setitem__(self):
        warnings.filterwarnings("ignore", category=FutureWarning)
        k = "foo"
        v1 = "bar"
        v2 = "baz"
        d = {k: v1}
        r = FakeResource(mock.Mock(), **d)
        assert r[k] == v1
        r[k] = v2
        assert r[k] == v2

    def test__delitem__(self):
        warnings.filterwarnings("ignore", category=FutureWarning)
        k = "foo"
        v = "bar"
        d = {k: v}
        r = FakeResource(mock.Mock(), **d)
        assert k in r
        assert r[k] == v
        del r[k]
        assert k not in r

    def test_foo(self):
        k = "foo"
        v = "bar"
        d = {k: v}
        r = FakeResource(mock.Mock(), **d)
        assert r.foo == v


class TestContainsDictKeyValues:
    def test_empty_value_dict(self):
        r = FakeResource(mock.Mock(), foo={"a": 1, "b": 2})
        assert _contains_dict_key_values(r, "foo", {}) is True

    def test_matching_single_key_value(self):
        r = FakeResource(mock.Mock(), foo={"a": 1, "b": 2})
        assert _contains_dict_key_values(r, "foo", {"a": 1}) is True

    def test_matching_multiple_key_values(self):
        r = FakeResource(mock.Mock(), foo={"a": 1, "b": 2, "c": 3})
        assert _contains_dict_key_values(r, "foo", {"a": 1, "b": 2}) is True

    def test_non_matching_key_value(self):
        r = FakeResource(mock.Mock(), foo={"a": 1, "b": 2})
        assert _contains_dict_key_values(r, "foo", {"a": 2}) is False

    def test_missing_key_in_item(self):
        r = FakeResource(mock.Mock(), foo={"a": 1})
        assert _contains_dict_key_values(r, "foo", {"b": 2}) is False

    def test_missing_field_in_resource(self):
        r = FakeResource(mock.Mock())
        assert _contains_dict_key_values(r, "nonexistent", {"a": 1}) is False

    def test_non_dict_field_value(self):
        r = FakeResource(mock.Mock(), foo="not_a_dict")
        assert _contains_dict_key_values(r, "foo", {"a": 1}) is False

    def test_nested_dict_values(self):
        r = FakeResource(mock.Mock(), foo={"nested": {"x": 10}, "simple": "value"})
        assert _contains_dict_key_values(r, "foo", {"nested": {"x": 10}}) is True
        assert _contains_dict_key_values(r, "foo", {"nested": {"x": 20}}) is False


class TestMatchesPattern:
    def test_pattern_matches(self):
        r = FakeResource(mock.Mock(), name="test-app-123")
        assert _matches_pattern(r, "name", r"test-.*-\d+") is True

    def test_pattern_does_not_match(self):
        r = FakeResource(mock.Mock(), name="production-app")
        assert _matches_pattern(r, "name", r"test-.*-\d+") is False

    def test_missing_field_returns_false(self):
        r = FakeResource(mock.Mock())
        assert _matches_pattern(r, "nonexistent", ".*") is False

    def test_empty_pattern_matches_any_string(self):
        r = FakeResource(mock.Mock(), description="any text here")
        assert _matches_pattern(r, "description", "") is True

    def test_partial_match_returns_true(self):
        r = FakeResource(mock.Mock(), title="My Great App")
        assert _matches_pattern(r, "title", "Great") is True


class TestMatchesExact:
    def test_exact_match_returns_true(self):
        r = FakeResource(mock.Mock(), name="test-app")
        assert _matches_exact(r, "name", "test-app") is True

    def test_no_match_returns_false(self):
        r = FakeResource(mock.Mock(), name="test-app")
        assert _matches_exact(r, "name", "other-app") is False

    def test_missing_field_returns_false(self):
        r = FakeResource(mock.Mock())
        assert _matches_exact(r, "nonexistent", "value") is False


class TestResourceSequenceFetchesOnce:
    @responses.activate
    def test_reading_the_same_sequence_twice_makes_one_request(self):
        mock_get = responses.get(
            "https://connect.example/__api__/v1/environments",
            json=load_mock("v1/environments.json"),
        )
        c = Client("https://connect.example", "12345")
        c._ctx.version = None

        environments = c.environments
        count = len(environments)
        assert count > 0
        assert len(list(environments)) == count
        assert environments[0]["id"] == "314"
        assert str(environments) == str(list(environments))

        assert mock_get.call_count == 1

    @responses.activate
    def test_obtaining_the_sequence_again_makes_another_request(self):
        mock_get = responses.get(
            "https://connect.example/__api__/v1/environments",
            json=load_mock("v1/environments.json"),
        )
        c = Client("https://connect.example", "12345")
        c._ctx.version = None

        assert len(c.environments) == len(c.environments)

        assert mock_get.call_count == 2

    @responses.activate
    def test_fetch_with_conditions_always_asks_connect(self):
        mock_get = responses.get(
            "https://connect.example/__api__/v1/environments",
            json=load_mock("v1/environments.json"),
        )
        c = Client("https://connect.example", "12345")
        c._ctx.version = None

        environments = c.environments
        len(environments)
        environments.find_by(id="314")

        assert mock_get.call_count == 2


class TestResourceIsAMapping:
    @responses.activate
    def test(self):
        responses.get(
            "https://connect.example/__api__/v1/environments",
            json=load_mock("v1/environments.json"),
        )
        c = Client("https://connect.example", "12345")
        c._ctx.version = None

        environment = c.environments[0]

        assert environment.get("id") == "314"
        assert environment.get("not-a-field") is None
        assert environment.get("not-a-field", "fallback") == "fallback"
        assert "id" in environment
        assert "id" in list(environment)
        assert len(environment) == len(environment.keys()) == len(environment.values())
        assert ("id", "314") in environment.items()


class TestUpdateAndDestroyAreOptIn:
    @responses.activate
    def test_resource_that_declares_neither_sends_no_request(self):
        content_guid = "f2f37341-e21d-3d80-c698-a935ad614066"
        responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}",
            json=load_mock(f"v1/content/{content_guid}.json"),
        )
        responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}/packages",
            json=load_mock(f"v1/content/{content_guid}/packages.json"),
        )
        c = Client("https://connect.example", "12345")
        c._ctx.version = None

        package = c.content.find(content_guid).packages[0]

        assert not hasattr(package, "destroy")
        calls = len(responses.calls)
        package.update(name="local-only")  # pyright: ignore[reportAttributeAccessIssue]
        assert len(responses.calls) == calls

    @responses.activate
    def test_resource_that_declares_destroy_only(self):
        content_guid = "f2f37341-e21d-3d80-c698-a935ad614066"
        responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}",
            json=load_mock(f"v1/content/{content_guid}.json"),
        )
        responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}/bundles/101",
            json=load_mock(f"v1/content/{content_guid}/bundles/101.json"),
        )
        mock_delete = responses.delete(
            f"https://connect.example/__api__/v1/content/{content_guid}/bundles/101",
        )
        c = Client("https://connect.example", "12345")

        bundle = c.content.find(content_guid).bundles.find("101")
        calls = len(responses.calls)
        bundle.update(size=1)  # pyright: ignore[reportAttributeAccessIssue]
        assert len(responses.calls) == calls

        bundle.destroy()
        assert mock_delete.call_count == 1


def _mock_two_pages_of_packages():
    def page(number: int, names: list):
        return responses.get(
            "https://connect.example/__api__/v1/packages",
            json={
                "results": [
                    {"language": "python", "name": name, "version": "1.0.0"} for name in names
                ],
                "current_page": number,
                "total": 3,
            },
            match=[matchers.query_param_matcher({"page_number": number}, strict_match=False)],
        )

    return page(1, ["flask", "posit"]), page(2, ["requests"])


class TestOffsetPaginatedResourceSequence:
    @responses.activate
    def test_reading_the_first_resource_requests_only_the_first_page(self):
        first_page, second_page = _mock_two_pages_of_packages()
        c = Client("https://connect.example", "12345")
        c._ctx.version = None

        assert c.packages[0]["name"] == "flask"

        assert first_page.call_count == 1
        assert second_page.call_count == 0

    @responses.activate
    def test_reading_the_same_sequence_twice_requests_each_page_once(self):
        first_page, second_page = _mock_two_pages_of_packages()
        c = Client("https://connect.example", "12345")
        c._ctx.version = None

        packages = c.packages
        assert [package["name"] for package in packages] == ["flask", "posit", "requests"]
        assert len(packages) == 3
        assert packages[-1]["name"] == "requests"
        assert [package["name"] for package in packages[1:]] == ["posit", "requests"]
        assert [package["name"] for package in packages] == ["flask", "posit", "requests"]

        assert first_page.call_count == 1
        assert second_page.call_count == 1

    @responses.activate
    def test_stopping_early_leaves_later_pages_unrequested_until_they_are_read(self):
        first_page, second_page = _mock_two_pages_of_packages()
        c = Client("https://connect.example", "12345")
        c._ctx.version = None

        packages = c.packages
        assert next(iter(packages))["name"] == "flask"
        assert [package["name"] for package in packages[:2]] == ["flask", "posit"]
        assert second_page.call_count == 0

        assert packages[2]["name"] == "requests"
        assert first_page.call_count == 1
        assert second_page.call_count == 1

    @responses.activate
    def test_obtaining_the_sequence_again_requests_again(self):
        first_page, _ = _mock_two_pages_of_packages()
        c = Client("https://connect.example", "12345")
        c._ctx.version = None

        assert c.packages[0] == c.packages[0]

        assert first_page.call_count == 2

    @responses.activate
    def test_fetch_with_conditions_always_asks_connect(self):
        first_page, second_page = _mock_two_pages_of_packages()
        c = Client("https://connect.example", "12345")
        c._ctx.version = None

        packages = c.packages
        len(packages)
        found = packages.find_by(name="requests")

        assert found is not None
        assert found["name"] == "requests"
        assert first_page.call_count == 2
        assert second_page.call_count == 2

    @responses.activate
    def test_finding_a_resource_on_the_first_page_requests_only_that_page(self):
        first_page, second_page = _mock_two_pages_of_packages()
        c = Client("https://connect.example", "12345")
        c._ctx.version = None

        found = c.packages.find_by(name="posit")

        assert found is not None
        assert first_page.call_count == 1
        assert second_page.call_count == 0

    @responses.activate
    def test_checking_for_any_resources_requests_only_the_first_page(self):
        first_page, second_page = _mock_two_pages_of_packages()
        c = Client("https://connect.example", "12345")
        c._ctx.version = None

        assert c.packages

        assert first_page.call_count == 1
        assert second_page.call_count == 0

    @responses.activate
    def test_an_index_that_is_not_an_integer_is_a_type_error(self):
        _mock_two_pages_of_packages()
        c = Client("https://connect.example", "12345")
        c._ctx.version = None

        with pytest.raises(TypeError):
            c.packages["flask"]  # pyright: ignore[reportArgumentType, reportCallIssue]

    @responses.activate
    def test_a_failed_page_is_not_mistaken_for_the_end(self):
        # responses serves the first of several matching mocks once, then the next.
        responses.get(
            "https://connect.example/__api__/v1/packages",
            status=500,
            match=[matchers.query_param_matcher({"page_number": 2}, strict_match=False)],
        )
        _mock_two_pages_of_packages()
        c = Client("https://connect.example", "12345")
        c._ctx.version = None

        packages = c.packages
        with pytest.raises(requests.HTTPError):
            len(packages)

        assert len(packages) == 3


class TestCursorPaginatedResourceSequence:
    # No resource in the Protocol style is cursor-paginated yet, so until visits and shiny
    # usage are migrated this builds the sequence the way their accessors will.
    @staticmethod
    def _visits(c: Client):
        return _CursorPaginatedResourceSequence(c._ctx, "v1/instrumentation/content/visits")

    @staticmethod
    def _mock_two_pages_of_visits():
        url = "https://connect.example/__api__/v1/instrumentation/content/visits"
        first_page = responses.get(
            url,
            json=load_mock("v1/instrumentation/content/visits?limit=500.json"),
            match=[matchers.query_param_matcher({"limit": 500})],
        )
        second_page = responses.get(
            url,
            json=load_mock("v1/instrumentation/content/visits?limit=500&next=23948901087.json"),
            match=[matchers.query_param_matcher({"next": "23948901087", "limit": 500})],
        )
        return first_page, second_page

    @responses.activate
    def test_reading_the_first_resource_requests_only_the_first_page(self):
        first_page, second_page = self._mock_two_pages_of_visits()
        c = Client("https://connect.example", "12345")

        assert self._visits(c)[0]["content_guid"] == "bd1d2285-6c80-49af-8a83-a200effe3cb3"

        assert first_page.call_count == 1
        assert second_page.call_count == 0

    @responses.activate
    def test_reading_the_same_sequence_twice_requests_each_page_once(self):
        first_page, second_page = self._mock_two_pages_of_visits()
        c = Client("https://connect.example", "12345")

        visits = self._visits(c)
        count = len(visits)
        assert count > 0
        assert len(list(visits)) == count

        assert first_page.call_count == 1
        assert second_page.call_count == 1

    @responses.activate
    def test_obtaining_the_sequence_again_requests_again(self):
        first_page, _ = self._mock_two_pages_of_visits()
        c = Client("https://connect.example", "12345")

        assert self._visits(c)[0] == self._visits(c)[0]

        assert first_page.call_count == 2

    @responses.activate
    def test_fetch_with_conditions_always_asks_connect(self):
        url = "https://connect.example/__api__/v1/instrumentation/content/visits"
        first_page, _ = self._mock_two_pages_of_visits()
        narrowed = responses.get(
            url,
            json=load_mock("v1/instrumentation/content/visits?limit=500&next=23948901087.json"),
            match=[matchers.query_param_matcher({"content_guid": "abc", "limit": 500})],
        )
        c = Client("https://connect.example", "12345")

        visits = self._visits(c)
        visits[0]
        assert list(visits.fetch(content_guid="abc")) == []

        assert first_page.call_count == 1
        assert narrowed.call_count == 1
