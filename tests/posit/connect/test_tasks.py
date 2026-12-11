import pytest
import responses
from responses import BaseResponse, matchers

from posit import connect

from .api import load_mock_dict


class TestTaskAttributes:
    @classmethod
    def setup_class(cls):
        uid = "jXhOhdm5OOSkGhJw"
        with responses.RequestsMock() as mocked:
            mocked.get(
                f"https://connect.example/__api__/v1/tasks/{uid}",
                json=load_mock_dict(f"v1/tasks/{uid}.json"),
            )
            c = connect.Client("https://connect.example", "12345")
            cls.task = c.tasks.find(uid)

    def test_id(self):
        assert self.task["id"] == "jXhOhdm5OOSkGhJw"

    def test_is_finished(self):
        assert self.task.is_finished

    def test_output(self):
        assert self.task["output"] == [
            "Building static content...",
            "Launching static content...",
        ]

    def test_error_code(self):
        assert self.task.error_code == 1

    def test_error_message(self):
        assert (
            self.task.error_message
            == "Unable to render: Rendering exited abnormally: exit status 1"
        )

    def test_result(self):
        assert self.task["result"] is None

    def test_is_a_mapping_of_its_fields(self):
        assert dict(self.task) == load_mock_dict("v1/tasks/jXhOhdm5OOSkGhJw.json")


class TestTaskRefresh:
    @responses.activate
    def test(self):
        uid = "jXhOhdm5OOSkGhJw"

        # behavior
        mock_tasks_get = [
            responses.get(
                f"https://connect.example/__api__/v1/tasks/{uid}",
                json={**load_mock_dict(f"v1/tasks/{uid}.json"), "finished": False},
            ),
            responses.get(
                f"https://connect.example/__api__/v1/tasks/{uid}",
                json={**load_mock_dict(f"v1/tasks/{uid}.json"), "finished": True},
            ),
        ]

        # setup
        c = connect.Client("https://connect.example", "12345")
        task = c.tasks.find(uid)
        assert not task.is_finished

        # invoke
        task.refresh()

        # assert
        assert task.is_finished
        assert mock_tasks_get[0].call_count == 1
        assert mock_tasks_get[1].call_count == 1

    @responses.activate
    def test_with_params(self):
        uid = "jXhOhdm5OOSkGhJw"
        params = {"first": 10, "wait": 10}

        # behavior
        mock_tasks_get = [
            responses.get(
                f"https://connect.example/__api__/v1/tasks/{uid}",
                json={**load_mock_dict(f"v1/tasks/{uid}.json"), "finished": False},
            ),
            responses.get(
                f"https://connect.example/__api__/v1/tasks/{uid}",
                json={**load_mock_dict(f"v1/tasks/{uid}.json"), "finished": True},
                match=[matchers.query_param_matcher(params)],
            ),
        ]

        # setup
        c = connect.Client("https://connect.example", "12345")
        task = c.tasks.find(uid)
        assert not task.is_finished

        # invoke
        task.refresh(**params)

        # assert
        assert task.is_finished
        assert mock_tasks_get[0].call_count == 1
        assert mock_tasks_get[1].call_count == 1

    @responses.activate
    def test_old_update_fails_instead_of_silently_not_polling(self):
        uid = "jXhOhdm5OOSkGhJw"
        mock_tasks_get = responses.get(
            f"https://connect.example/__api__/v1/tasks/{uid}",
            json={**load_mock_dict(f"v1/tasks/{uid}.json"), "finished": False},
        )
        c = connect.Client("https://connect.example", "12345")
        task = c.tasks.find(uid)

        with pytest.raises(AttributeError, match="refresh"):
            task.update(wait=1)  # pyright: ignore[reportAttributeAccessIssue]

        assert not task.is_finished
        assert "wait" not in task
        assert mock_tasks_get.call_count == 1

    @responses.activate
    def test_unfinished_task_has_no_outcome(self):
        uid = "jXhOhdm5OOSkGhJw"
        responses.get(
            f"https://connect.example/__api__/v1/tasks/{uid}",
            json={**load_mock_dict(f"v1/tasks/{uid}.json"), "finished": False},
        )
        c = connect.Client("https://connect.example", "12345")

        task = c.tasks.find(uid)

        assert task.error_code is None
        assert task.error_message is None


class TestTaskWaitFor:
    @responses.activate
    def test(self):
        uid = "jXhOhdm5OOSkGhJw"

        # behavior
        mock_tasks_get = [
            responses.get(
                f"https://connect.example/__api__/v1/tasks/{uid}",
                json={**load_mock_dict(f"v1/tasks/{uid}.json"), "finished": False},
            ),
            responses.get(
                f"https://connect.example/__api__/v1/tasks/{uid}",
                json={**load_mock_dict(f"v1/tasks/{uid}.json"), "finished": True},
                match=[matchers.query_param_matcher({"wait": 1})],
            ),
        ]

        # setup
        c = connect.Client("https://connect.example", "12345")
        task = c.tasks.find(uid)
        assert not task.is_finished

        # invoke
        task.wait_for(wait=1)

        # assert
        assert task.is_finished
        assert mock_tasks_get[0].call_count == 1
        assert mock_tasks_get[1].call_count == 1

    @responses.activate
    def test_with_custom_wait(self):
        uid = "jXhOhdm5OOSkGhJw"

        # behavior
        mock_tasks_get = [
            responses.get(
                f"https://connect.example/__api__/v1/tasks/{uid}",
                json={**load_mock_dict(f"v1/tasks/{uid}.json"), "finished": False},
            ),
            responses.get(
                f"https://connect.example/__api__/v1/tasks/{uid}",
                json={**load_mock_dict(f"v1/tasks/{uid}.json"), "finished": True},
                match=[matchers.query_param_matcher({"wait": 5})],
            ),
        ]

        # setup
        c = connect.Client("https://connect.example", "12345")
        task = c.tasks.find(uid)
        assert not task.is_finished

        # invoke
        task.wait_for(wait=5)

        # assert
        assert task.is_finished
        assert mock_tasks_get[0].call_count == 1
        assert mock_tasks_get[1].call_count == 1

    @responses.activate
    def test_immediate_completion(self):
        uid = "jXhOhdm5OOSkGhJw"

        # behavior
        mock_tasks_get = [
            responses.get(
                f"https://connect.example/__api__/v1/tasks/{uid}",
                json={**load_mock_dict(f"v1/tasks/{uid}.json"), "finished": True},
            ),
        ]

        # setup
        c = connect.Client("https://connect.example", "12345")
        task = c.tasks.find(uid)
        assert task.is_finished

        # invoke
        task.wait_for(wait=1)

        # assert
        assert task.is_finished
        assert mock_tasks_get[0].call_count == 1

    @responses.activate
    def test_maximum_attempts(self):
        uid = "jXhOhdm5OOSkGhJw"

        # behavior
        mock_tasks_get = [
            responses.get(
                f"https://connect.example/__api__/v1/tasks/{uid}",
                json={**load_mock_dict(f"v1/tasks/{uid}.json"), "finished": False},
            ),
        ]

        # setup
        c = connect.Client("https://connect.example", "12345")
        task = c.tasks.find(uid)
        assert not task.is_finished

        # invoke and assert
        with pytest.raises(TimeoutError):
            task.wait_for(wait=1, max_attempts=1)

        # assert
        assert not task.is_finished
        assert mock_tasks_get[0].call_count == 2  # 1 for initial check, 1 for timeout check


class TestTasksFind:
    @responses.activate
    def test(self):
        uid = "jXhOhdm5OOSkGhJw"

        # behavior
        mock_tasks_get: BaseResponse = responses.get(
            f"https://connect.example/__api__/v1/tasks/{uid}",
            json={**load_mock_dict(f"v1/tasks/{uid}.json"), "finished": False},
        )

        # setup
        c = connect.Client("https://connect.example", "12345")

        # invoke
        task = c.tasks.find(uid)

        # assert
        assert task["id"] == uid
        assert mock_tasks_get.call_count == 1

    @responses.activate
    def test_with_params(self):
        uid = "jXhOhdm5OOSkGhJw"
        params = {"first": 10, "wait": 10}

        # behavior
        mock_tasks_get: BaseResponse = responses.get(
            f"https://connect.example/__api__/v1/tasks/{uid}",
            json=load_mock_dict(f"v1/tasks/{uid}.json"),
            match=[matchers.query_param_matcher(params)],
        )

        # setup
        c = connect.Client("https://connect.example", "12345")

        # invoke
        task = c.tasks.find(uid, **params)

        # assert
        assert task["id"] == uid
        assert mock_tasks_get.call_count == 1

    def test_tasks_cannot_be_listed(self):
        c = connect.Client("https://connect.example", "12345")

        with pytest.raises(TypeError):
            iter(c.tasks)  # pyright: ignore[reportArgumentType, reportCallIssue]
