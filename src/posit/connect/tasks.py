"""Task resources."""

from __future__ import annotations

import posixpath

from typing_extensions import TYPE_CHECKING, Protocol, runtime_checkable

from .resources import Resource, _Resource

if TYPE_CHECKING:
    from .context import Context


class Task(Resource, Protocol):
    @property
    def is_finished(self) -> bool:
        """The task state.

        If True, the task has completed. The task may have exited successfully
        or have failed. Inspect the error_code to determine if the task finished
        successfully or not.

        Returns
        -------
        bool
        """
        ...

    @property
    def error_code(self) -> int | None:
        """The error code.

        The error code produced by the task. A non-zero value represent an
        error. A zero value represents no error.

        Returns
        -------
        int | None
            Non-zero value indicates an error.
        """
        ...

    @property
    def error_message(self) -> str | None:
        """The error message.

        Returns
        -------
        str | None
            Human readable error message, or None on success or not finished.
        """
        ...

    def refresh(self, *, first: int | None = None, wait: int | None = None) -> None:
        """Refresh the task with its current state on the server.

        Parameters
        ----------
        first : int, optional
            Line to start output on.
        wait : int, optional
            Maximum number of seconds to wait for the task to complete.

        See Also
        --------
        task.wait_for : Wait for the task to complete.

        Notes
        -----
        When waiting for a task to complete, one should consider utilizing `task.wait_for`.

        Examples
        --------
        >>> task["output"]
        [
            "Lorem ipsum dolor sit amet, consectetur adipiscing elit, sed do eiusmod tempor incididunt ut labore et dolore magna aliqua."
        ]
        >>> task.refresh()
        >>> task["output"]
        [
            "Lorem ipsum dolor sit amet, consectetur adipiscing elit, sed do eiusmod tempor incididunt ut labore et dolore magna aliqua.",
            "Pretium aenean pharetra magna ac placerat vestibulum lectus mauris."
        ]
        """
        ...

    def wait_for(self, *, wait: int = 1, max_attempts: int | None = None) -> None:
        """Wait for the task to finish.

        Parameters
        ----------
        wait : int, default 1
            Maximum wait time in seconds between polling requests.
        max_attempts : int | None, default None
            Maximum number of polling attempts. If None, polling will continue indefinitely.

        Raises
        ------
        TimeoutError
            If the task does not finish within the maximum attempts.

        Notes
        -----
        If the task finishes before the wait time or maximum attempts are reached, the function will return immediately. For example, if the wait time is set to 5 seconds and the task finishes in 2 seconds, the function will return after 2 seconds.

        If the task does not finished after the maximum attempts, a TimeoutError will be raised. By default, the maximum attempts is None, which means the function will wait indefinitely until the task finishes.

        Examples
        --------
        >>> task.wait_for()
        None

        Waiting for a task to finish with a custom wait time.

        >>> task.wait_for(wait=5)
        None

        Waiting for a task with a maximum number of attempts.

        >>> task.wait_for(max_attempts=3)
        None
        """
        ...


@runtime_checkable
class Tasks(Protocol):
    """The tasks on a Connect server.

    Connect cannot list tasks, so a task is only ever found by its identifier.
    """

    def find(self, uid: str, /, *, first: int | None = None, wait: int | None = None) -> Task:
        """Find a task by its identifier.

        Parameters
        ----------
        uid : str
            Task identifier.
        first : int, optional
            Line to start output on.
        wait : int, optional
            Maximum number of seconds to wait for the task to complete.

        Returns
        -------
        Task
        """
        ...


def _params(first: int | None, wait: int | None) -> dict[str, int]:
    params = {"first": first, "wait": wait}
    return {key: value for key, value in params.items() if value is not None}


class _Task(_Resource, Task):
    @property
    def is_finished(self) -> bool:
        return self.get("finished", False)

    @property
    def error_code(self) -> int | None:
        return self["code"] if self.is_finished else None

    @property
    def error_message(self) -> str | None:
        return self.get("error") if self.is_finished else None

    def refresh(self, *, first: int | None = None, wait: int | None = None) -> None:
        response = self._ctx.client.get(self._path, params=_params(first, wait))
        super().update(**response.json())

    def update(self, *_args, **_kwargs) -> None:  # pyright: ignore[reportIncompatibleMethodOverride]
        # Without this, 0.x polling loops calling task.update() would fall through
        # to dict.update, make no request and never finish.
        raise AttributeError("'Task' object has no attribute 'update'. Use 'refresh' instead.")

    def wait_for(self, *, wait: int = 1, max_attempts: int | None = None) -> None:
        attempts = 0
        while not self.is_finished:
            if max_attempts is not None and attempts >= max_attempts:
                break
            self.refresh(wait=wait)
            attempts += 1

        if not self.is_finished:
            raise TimeoutError(
                f"Task {self['id']} did not finish within the specified wait time or maximum attempts."
            )


class _Tasks(Tasks):
    def __init__(self, ctx: Context, path: str) -> None:
        self._ctx = ctx
        self._path = path

    def find(self, uid: str, /, *, first: int | None = None, wait: int | None = None) -> Task:
        path = posixpath.join(self._path, uid)
        response = self._ctx.client.get(path, params=_params(first, wait))
        return _Task(self._ctx, path, **response.json())


def _task_from_response(ctx: Context, result: dict) -> Task:
    """Build a task from an endpoint that answers with the task itself, not its identifier."""
    return _Task(ctx, posixpath.join("v1/tasks", str(result["id"])), **result)
