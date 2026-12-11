import json

import pytest
import responses

from posit.connect.client import Client

from .api import load_mock_dict

RUNTIME_CACHES_URL = "https://connect.example/__api__/v1/system/caches/runtime"


def mock_destroy(task_id: str = "12345"):
    mock_delete = responses.delete(RUNTIME_CACHES_URL, json={"task_id": task_id})
    mock_task = responses.get(
        f"https://connect.example/__api__/v1/tasks/{task_id}",
        json={"id": task_id},
    )
    return mock_delete, mock_task


def request_body(call) -> dict:
    return json.loads(call.request.body)


class TestSystemRuntimeCaches:
    @responses.activate
    def test_reads_as_a_sequence_with_one_request(self):
        mock_get = responses.get(
            RUNTIME_CACHES_URL, json=load_mock_dict("v1/system/caches/runtime.json")
        )
        client = Client(api_key="12345", url="https://connect.example")

        runtimes = client.system.caches.runtime

        assert len(runtimes) == 1
        assert [dict(runtime) for runtime in runtimes] == [
            {"language": "python", "version": "3.12.0", "image_name": "Local"}
        ]
        assert runtimes[0]["language"] == "python"
        assert mock_get.call_count == 1

        len(client.system.caches.runtime)
        assert mock_get.call_count == 2

    @responses.activate
    def test_fetch(self):
        mock_get = responses.get(
            RUNTIME_CACHES_URL, json=load_mock_dict("v1/system/caches/runtime.json")
        )
        client = Client(api_key="12345", url="https://connect.example")

        runtimes = list(client.system.caches.runtime.fetch())

        assert [dict(runtime) for runtime in runtimes] == [
            {"language": "python", "version": "3.12.0", "image_name": "Local"}
        ]
        assert mock_get.call_count == 1
        assert mock_get.calls[0].request.url == RUNTIME_CACHES_URL

    @responses.activate
    def test_find_by(self):
        mock_get = responses.get(
            RUNTIME_CACHES_URL, json=load_mock_dict("v1/system/caches/runtime.json")
        )
        client = Client(api_key="12345", url="https://connect.example")

        found = client.system.caches.runtime.find_by(language="python", version="3.12.0")
        missing = client.system.caches.runtime.find_by(language="r")

        assert found is not None
        assert found["image_name"] == "Local"
        assert missing is None
        # Connect does not narrow runtime caches, so no conditions are sent.
        assert [call.request.url for call in mock_get.calls] == [RUNTIME_CACHES_URL] * 2

    @responses.activate
    def test_destroy(self):
        mock_delete, mock_task = mock_destroy()
        client = Client(api_key="12345", url="https://connect.example")

        task = client.system.caches.runtime.destroy(
            language="python", version="3.12.0", image_name="Local"
        )

        assert task is not None
        assert task["id"] == "12345"
        assert mock_delete.call_count == 1
        assert request_body(mock_delete.calls[0]) == {
            "language": "python",
            "version": "3.12.0",
            "image_name": "Local",
        }
        assert mock_task.call_count == 1

    @responses.activate
    def test_destroy_dry_run(self):
        mock_delete = responses.delete(
            RUNTIME_CACHES_URL,
            json={
                "language": "python",
                "version": "3.12.0",
                "image_name": "Local",
                "task_id": None,
            },
        )
        client = Client(api_key="12345", url="https://connect.example")

        task = client.system.caches.runtime.destroy(
            language="python", version="3.12.0", image_name="Local", dry_run=True
        )

        assert task is None
        assert request_body(mock_delete.calls[0]) == {
            "language": "python",
            "version": "3.12.0",
            "image_name": "Local",
            "dry_run": True,
        }

    @responses.activate
    def test_find_and_create_make_no_request(self):
        client = Client(api_key="12345", url="https://connect.example")

        with pytest.raises(AttributeError, match="fetch"):
            client.system.caches.runtime.find()  # pyright: ignore[reportAttributeAccessIssue]
        with pytest.raises(AttributeError):
            client.system.caches.runtime.create(language="python")  # pyright: ignore[reportAttributeAccessIssue]

        assert len(responses.calls) == 0


class TestSystemRuntimeCache:
    @responses.activate
    def test_destroy(self):
        mock_get = responses.get(
            RUNTIME_CACHES_URL, json=load_mock_dict("v1/system/caches/runtime.json")
        )
        mock_delete, mock_task = mock_destroy()
        client = Client(api_key="12345", url="https://connect.example")

        runtimes = client.system.caches.runtime
        for runtime in runtimes:
            task = runtime.destroy()
            assert task is not None
            assert task["id"] == "12345"

        assert mock_get.call_count == 1
        assert mock_delete.call_count == len(runtimes)
        assert request_body(mock_delete.calls[0]) == {
            "language": "python",
            "version": "3.12.0",
            "image_name": "Local",
        }
        assert mock_task.call_count == len(runtimes)

    @responses.activate
    def test_destroy_dry_run(self):
        responses.get(RUNTIME_CACHES_URL, json=load_mock_dict("v1/system/caches/runtime.json"))
        mock_delete = responses.delete(
            RUNTIME_CACHES_URL,
            json={
                "language": "python",
                "version": "3.12.0",
                "image_name": "Local",
                "task_id": None,
            },
        )
        client = Client(api_key="12345", url="https://connect.example")

        task = client.system.caches.runtime[0].destroy(dry_run=True)

        assert task is None
        assert request_body(mock_delete.calls[0]) == {
            "language": "python",
            "version": "3.12.0",
            "image_name": "Local",
            "dry_run": True,
        }
