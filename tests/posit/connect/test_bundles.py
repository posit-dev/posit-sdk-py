import io
from unittest import mock

import pytest
import requests
import responses
from responses import matchers

from posit.connect import Client

from .api import get_path, load_mock


class TestBundleDestroy:
    @responses.activate
    def test(self):
        content_guid = "f2f37341-e21d-3d80-c698-a935ad614066"
        bundle_id = "101"

        # behavior
        mock_content_get = responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}",
            json=load_mock(f"v1/content/{content_guid}.json"),
        )

        mock_bundle_get = responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}/bundles/{bundle_id}",
            json=load_mock(f"v1/content/{content_guid}/bundles/{bundle_id}.json"),
        )

        mock_bundle_delete = responses.delete(
            f"https://connect.example/__api__/v1/content/{content_guid}/bundles/{bundle_id}",
        )

        # setup
        c = Client("https://connect.example", "12345")
        bundle = c.content.find(content_guid).bundles.find(bundle_id)

        # invoke
        bundle.destroy()

        # assert
        assert mock_content_get.call_count == 1
        assert mock_bundle_get.call_count == 1
        assert mock_bundle_delete.call_count == 1


class TestBundleDeploy:
    @responses.activate
    def test(self):
        content_guid = "f2f37341-e21d-3d80-c698-a935ad614066"
        bundle_id = "101"
        task_id = "jXhOhdm5OOSkGhJw"

        # behavior
        mock_content_get = responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}",
            json=load_mock(f"v1/content/{content_guid}.json"),
        )

        mock_bundle_get = responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}/bundles/{bundle_id}",
            json=load_mock(f"v1/content/{content_guid}/bundles/{bundle_id}.json"),
        )

        mock_bundle_deploy = responses.post(
            f"https://connect.example/__api__/v1/content/{content_guid}/deploy",
            match=[matchers.json_params_matcher({"bundle_id": bundle_id})],
            json={"task_id": task_id},
        )

        mock_tasks_get = responses.get(
            f"https://connect.example/__api__/v1/tasks/{task_id}",
            json=load_mock(f"v1/tasks/{task_id}.json"),
        )

        # setup
        c = Client("https://connect.example", "12345")
        bundle = c.content.find(content_guid).bundles.find(bundle_id)

        # invoke
        task = bundle.deploy()

        # assert
        assert task["id"] == task_id
        assert mock_content_get.call_count == 1
        assert mock_bundle_get.call_count == 1
        assert mock_bundle_deploy.call_count == 1
        assert mock_tasks_get.call_count == 1


class TestBundleDownload:
    @mock.patch("builtins.open", new_callable=mock.mock_open)
    @responses.activate
    def test_output_as_str(self, mock_file: mock.MagicMock):
        content_guid = "f2f37341-e21d-3d80-c698-a935ad614066"
        bundle_id = "101"
        path = get_path(f"v1/content/{content_guid}/bundles/{bundle_id}/download/bundle.tar.gz")

        # behavior
        mock_content_get = responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}",
            json=load_mock(f"v1/content/{content_guid}.json"),
        )

        mock_bundle_get = responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}/bundles/{bundle_id}",
            json=load_mock(f"v1/content/{content_guid}/bundles/{bundle_id}.json"),
        )

        mock_bundle_download = responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}/bundles/{bundle_id}/download",
            body=path.read_bytes(),
        )

        # setup
        c = Client("https://connect.example", "12345")
        bundle = c.content.find(content_guid).bundles.find(bundle_id)

        # invoke
        bundle.download("pathname")

        # assert
        assert mock_content_get.call_count == 1
        assert mock_bundle_get.call_count == 1
        assert mock_bundle_download.call_count == 1
        mock_file.assert_called_once_with("pathname", "wb")

    @responses.activate
    def test_output_as_io(self):
        content_guid = "f2f37341-e21d-3d80-c698-a935ad614066"
        bundle_id = "101"
        path = get_path(f"v1/content/{content_guid}/bundles/{bundle_id}/download/bundle.tar.gz")

        # behavior
        mock_content_get = responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}",
            json=load_mock(f"v1/content/{content_guid}.json"),
        )

        mock_bundle_get = responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}/bundles/{bundle_id}",
            json=load_mock(f"v1/content/{content_guid}/bundles/{bundle_id}.json"),
        )

        mock_bundle_download = responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}/bundles/{bundle_id}/download",
            body=path.read_bytes(),
        )

        # setup
        c = Client("https://connect.example", "12345")
        bundle = c.content.find(content_guid).bundles.find(bundle_id)

        # invoke
        output = io.BytesIO()
        bundle.download(output)
        output.seek(0)

        # assert
        assert mock_content_get.call_count == 1
        assert mock_bundle_get.call_count == 1
        assert mock_bundle_download.call_count == 1
        assert output.read() == path.read_bytes()

    @responses.activate
    def test_invalid_arguments(self):
        content_guid = "f2f37341-e21d-3d80-c698-a935ad614066"
        bundle_id = "101"

        # behavior
        mock_content_get = responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}",
            json=load_mock(f"v1/content/{content_guid}.json"),
        )

        mock_bundle_get = responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}/bundles/{bundle_id}",
            json=load_mock(f"v1/content/{content_guid}/bundles/{bundle_id}.json"),
        )

        # setup
        c = Client("https://connect.example", "12345")
        bundle = c.content.find(content_guid).bundles.find(bundle_id)

        # invoke
        with pytest.raises(TypeError):
            bundle.download(
                None  # pyright: ignore[reportArgumentType]
            )

        # assert
        assert mock_content_get.call_count == 1
        assert mock_bundle_get.call_count == 1

    @responses.activate
    def test_read_only_stream_raises(self):
        content_guid = "f2f37341-e21d-3d80-c698-a935ad614066"
        bundle_id = "101"

        # behavior
        mock_content_get = responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}",
            json=load_mock(f"v1/content/{content_guid}.json"),
        )

        mock_bundle_get = responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}/bundles/{bundle_id}",
            json=load_mock(f"v1/content/{content_guid}/bundles/{bundle_id}.json"),
        )

        # setup
        c = Client("https://connect.example", "12345")
        bundle = c.content.find(content_guid).bundles.find(bundle_id)

        class _ReadOnly(io.RawIOBase):
            def readable(self):
                return True

            def readinto(self, b):
                return 0

        # invoke — BufferedReader is a BufferedIOBase but is not writable
        with pytest.raises(TypeError, match="not writable"):
            bundle.download(io.BufferedReader(_ReadOnly()))

        # assert
        assert mock_content_get.call_count == 1
        assert mock_bundle_get.call_count == 1

    @responses.activate
    def test_uses_reasonable_chunk_size(self):
        # iter_content() with default chunk_size=1 makes large downloads ~60x slower
        # and CPU-bound. Ensure we pass a non-trivial chunk_size.
        content_guid = "f2f37341-e21d-3d80-c698-a935ad614066"
        bundle_id = "101"

        # behavior
        responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}",
            json=load_mock(f"v1/content/{content_guid}.json"),
        )
        responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}/bundles/{bundle_id}",
            json=load_mock(f"v1/content/{content_guid}/bundles/{bundle_id}.json"),
        )
        responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}/bundles/{bundle_id}/download",
            body=b"",
        )

        # setup
        c = Client("https://connect.example", "12345")
        bundle = c.content.find(content_guid).bundles.find(bundle_id)

        # invoke
        output = io.BytesIO()
        with mock.patch.object(
            requests.Response, "iter_content", return_value=iter([])
        ) as mock_iter_content:
            bundle.download(output)

        # assert
        mock_iter_content.assert_called_once()
        call = mock_iter_content.call_args
        chunk_size = call.kwargs.get("chunk_size")
        if chunk_size is None and call.args:
            chunk_size = call.args[0]
        assert chunk_size is not None, "iter_content called without chunk_size"
        assert chunk_size >= 8192, f"expected chunk_size >= 8192, got {chunk_size!r}"


class TestBundlesCreate:
    @responses.activate
    def test(self):
        content_guid = "f2f37341-e21d-3d80-c698-a935ad614066"
        bundle_id = "101"
        pathname = get_path(
            f"v1/content/{content_guid}/bundles/{bundle_id}/download/bundle.tar.gz",
        )

        # behavior
        mock_content_get = responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}",
            json=load_mock(f"v1/content/{content_guid}.json"),
        )

        mock_bundle_post = responses.post(
            f"https://connect.example/__api__/v1/content/{content_guid}/bundles",
            json=load_mock(f"v1/content/{content_guid}/bundles/{bundle_id}.json"),
        )

        # setup
        c = Client("https://connect.example", "12345")
        content = c.content.find(content_guid)

        # invoke
        data = pathname.read_bytes()
        bundle = content.bundles.create(data)

        # # assert
        assert bundle["id"] == "101"
        assert mock_content_get.call_count == 1
        assert mock_bundle_post.call_count == 1

    @responses.activate
    def test_kwargs_pathname(self):
        content_guid = "f2f37341-e21d-3d80-c698-a935ad614066"
        bundle_id = "101"
        pathname = get_path(
            f"v1/content/{content_guid}/bundles/{bundle_id}/download/bundle.tar.gz",
        )

        # behavior
        mock_content_get = responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}",
            json=load_mock(f"v1/content/{content_guid}.json"),
        )

        mock_bundle_post = responses.post(
            f"https://connect.example/__api__/v1/content/{content_guid}/bundles",
            json=load_mock(f"v1/content/{content_guid}/bundles/{bundle_id}.json"),
        )

        # setup
        c = Client("https://connect.example", "12345")
        content = c.content.find(content_guid)

        # invoke
        pathname = str(pathname.absolute())
        bundle = content.bundles.create(pathname)

        # # assert
        assert bundle["id"] == "101"
        assert mock_content_get.call_count == 1
        assert mock_bundle_post.call_count == 1

    @responses.activate
    def test_invalid_arguments(self):
        content_guid = "f2f37341-e21d-3d80-c698-a935ad614066"

        # behavior
        responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}",
            json=load_mock(f"v1/content/{content_guid}.json"),
        )

        # setup
        c = Client("https://connect.example", "12345")
        content = c.content.find(content_guid)

        # invoke
        with pytest.raises(TypeError):
            content.bundles.create(
                None  # pyright: ignore[reportArgumentType]
            )


class TestBundlesFetch:
    @responses.activate
    def test(self):
        content_guid = "f2f37341-e21d-3d80-c698-a935ad614066"

        # behavior
        mock_content_get = responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}",
            json=load_mock(f"v1/content/{content_guid}.json"),
        )

        mock_bundles_get = responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}/bundles",
            json=load_mock(f"v1/content/{content_guid}/bundles.json"),
        )

        # setup
        c = Client("https://connect.example", "12345")

        # invoke
        bundles = list(c.content.find(content_guid).bundles.fetch())

        # assert
        assert mock_content_get.call_count == 1
        assert mock_bundles_get.call_count == 1
        assert len(bundles) == 1
        assert bundles[0]["id"] == "101"


class TestBundlesSequence:
    @responses.activate
    def test(self):
        content_guid = "f2f37341-e21d-3d80-c698-a935ad614066"

        # behavior
        mock_content_get = responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}",
            json=load_mock(f"v1/content/{content_guid}.json"),
        )

        mock_bundles_get = responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}/bundles",
            json=load_mock(f"v1/content/{content_guid}/bundles.json"),
        )

        # setup
        c = Client("https://connect.example", "12345")

        # invoke
        bundles = c.content.find(content_guid).bundles

        # assert
        assert len(bundles) == 1
        assert bundles[0]["id"] == "101"
        assert [bundle["id"] for bundle in bundles] == ["101"]
        assert mock_content_get.call_count == 1
        assert mock_bundles_get.call_count == 1


class TestBundlesFindBy:
    @responses.activate
    def test(self):
        content_guid = "f2f37341-e21d-3d80-c698-a935ad614066"

        # behavior
        responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}",
            json=load_mock(f"v1/content/{content_guid}.json"),
        )

        responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}/bundles",
            json=load_mock(f"v1/content/{content_guid}/bundles.json"),
        )

        # setup
        c = Client("https://connect.example", "12345")
        bundles = c.content.find(content_guid).bundles

        # invoke
        bundle = bundles.find_by(id="101")

        # assert
        assert bundle
        assert bundle["id"] == "101"
        assert bundles.find_by(id="not-a-bundle") is None


class TestBundlesFind:
    @responses.activate
    def test(self):
        content_guid = "f2f37341-e21d-3d80-c698-a935ad614066"
        bundle_id = "101"

        # behavior
        mock_content_get = responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}",
            json=load_mock(f"v1/content/{content_guid}.json"),
        )

        mock_bundle_get = responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}/bundles/{bundle_id}",
            json=load_mock(f"v1/content/{content_guid}/bundles/{bundle_id}.json"),
        )

        # setup
        c = Client("https://connect.example", "12345")

        # invoke
        bundle = c.content.find(content_guid).bundles.find(bundle_id)

        # assert
        assert mock_content_get.call_count == 1
        assert mock_bundle_get.call_count == 1
        assert bundle["id"] == bundle_id


class TestBundlesActive:
    @responses.activate
    def test_active_bundle_exists(self):
        content_guid = "f2f37341-e21d-3d80-c698-a935ad614066"

        # Create a modified copy of bundles.json with one bundle as active
        bundles_data = load_mock(f"v1/content/{content_guid}/bundles.json")
        active_bundles_data = bundles_data.copy()
        active_bundles_data[0]["active"] = True

        # behavior
        mock_content_get = responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}",
            json=load_mock(f"v1/content/{content_guid}.json"),
        )

        mock_bundles_get = responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}/bundles",
            json=active_bundles_data,
        )

        # setup
        c = Client("https://connect.example", "12345")
        c._ctx.version = None

        # invoke
        bundle = c.content.find(content_guid).bundles.active()

        # assert
        assert mock_content_get.call_count == 1
        assert mock_bundles_get.call_count == 1
        assert bundle is not None
        assert bundle["id"] == "101"
        assert bundle["active"] is True

    @responses.activate
    def test_no_active_bundle(self):
        content_guid = "f2f37341-e21d-3d80-c698-a935ad614066"

        # behavior
        mock_content_get = responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}",
            json=load_mock(f"v1/content/{content_guid}.json"),
        )

        mock_bundles_get = responses.get(
            f"https://connect.example/__api__/v1/content/{content_guid}/bundles",
            json=load_mock(f"v1/content/{content_guid}/bundles.json"),
        )

        # setup
        c = Client("https://connect.example", "12345")
        c._ctx.version = None

        # invoke
        bundle = c.content.find(content_guid).bundles.active()

        # assert
        assert mock_content_get.call_count == 1
        assert mock_bundles_get.call_count == 1
        assert bundle is None
