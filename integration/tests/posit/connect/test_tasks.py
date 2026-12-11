import time
from pathlib import Path

import pytest
from packaging import version

from posit import connect

from . import CONNECT_VERSION

BUNDLES = (Path(__file__).parent / "../../../resources/connect/bundles").resolve()


def _assert_outcome_is_reported(task):
    # Older Connect images lack the bundle's Python version, so the deployment
    # itself may fail there. What matters is that a finished task says which.
    assert isinstance(task.error_code, int)
    assert bool(task.error_message) == (task.error_code != 0)


class TestTasks:
    @classmethod
    def setup_class(cls):
        cls.client = connect.Client()
        cls.content = cls.client.content.create(
            name=f"test-tasks-{int(time.time())}",
            title="Test Tasks",
            access_type="all",
        )
        cls.bundle = cls.content.bundles.create(
            str(BUNDLES / "example-flask-minimal" / "bundle.tar.gz")
        )

    @classmethod
    def teardown_class(cls):
        cls.content.destroy()

    def test_find_task(self):
        """Test finding a task by its identifier."""
        deployed = self.bundle.deploy()

        task = self.client.tasks.find(deployed["id"])
        assert task["id"] == deployed["id"]
        assert "output" in task
        deployed.wait_for()

    def test_find_task_with_params(self):
        """Test finding a task while waiting and skipping output lines."""
        deployed = self.bundle.deploy()
        deployed.wait_for()

        task = self.client.tasks.find(deployed["id"], first=1, wait=1)
        assert task["id"] == deployed["id"]
        assert task.is_finished
        assert len(task["output"]) == len(deployed["output"]) - 1

    def test_refresh_task(self):
        """Test refreshing a task until it finishes."""
        task = self.bundle.deploy()

        for _ in range(60):
            task.refresh(wait=1)
            if task.is_finished:
                break

        assert task.is_finished
        assert task["finished"] is True

        task.refresh(first=1)
        assert task.is_finished

    def test_wait_for_task(self):
        """Test waiting for a task and reading its outcome."""
        task = self.bundle.deploy()
        assert task["id"]

        task.wait_for(wait=1, max_attempts=120)

        assert task.is_finished
        _assert_outcome_is_reported(task)

    def test_unfinished_task_has_no_outcome(self):
        """Test that the outcome is unknown until the task finishes."""
        task = self.bundle.deploy()
        if not task.is_finished:
            assert task.error_code is None
            assert task.error_message is None
        task.wait_for()

    def test_content_deploy_returns_task(self):
        """Test that deploying content returns a task that can be waited for."""
        self.bundle.deploy().wait_for()

        task = self.content.deploy()
        task.wait_for()
        assert task.is_finished
        _assert_outcome_is_reported(task)

    @pytest.mark.skipif(
        CONNECT_VERSION <= version.parse("2023.01.1"),
        reason="Quarto not available",
    )
    def test_render_returns_task(self):
        """Test that rendering content, through its variant, returns a task."""
        content = self.client.content.create(name=f"test-tasks-render-{int(time.time())}")
        try:
            bundle = content.bundles.create(
                str(BUNDLES / "example-quarto-minimal" / "bundle.tar.gz")
            )
            bundle.deploy().wait_for()

            task = content.render()
            assert task["id"]
            task.wait_for()
            assert task.is_finished
            assert task.error_code == 0
        finally:
            content.destroy()
