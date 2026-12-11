"""Bundle resources."""

from __future__ import annotations

import io
import posixpath

from typing_extensions import TYPE_CHECKING, Any, Iterable, Protocol, runtime_checkable

from .context import requires
from .resources import Resource, ResourceSequence, _Destroyable, _ResourceSequence

if TYPE_CHECKING:
    from .tasks import Task

# requests' default of chunk_size=1 iterates the response one byte at a time,
# making large downloads CPU-bound and ~60x slower than necessary.
CHUNK_SIZE = 64 * 1024


class Bundle(Resource, Protocol):
    def destroy(self) -> None:
        """Destroy the bundle.

        Warnings
        --------
        This operation is irreversible.
        """
        ...

    def deploy(self) -> Task:
        """Deploy the bundle.

        Spawns an asynchronous task, which activates the bundle.

        Returns
        -------
        Task
            The task for the deployment.

        Examples
        --------
        >>> task = bundle.deploy()
        >>> task.wait_for()
        None
        """
        ...

    def download(self, output: io.BufferedIOBase | str) -> None:
        """Download a bundle.

        Download a bundle to a file or memory.

        Parameters
        ----------
        output : io.BufferedIOBase or str
            An io.BufferedIOBase instance (e.g., io.BufferedWriter, io.BytesIO) or a str
            representing a relative or absolute path.

        Raises
        ------
        TypeError
            If the output is not of type `io.BufferedIOBase` or `str`, or if the
            `io.BufferedIOBase` instance is not writable.

        Examples
        --------
        Write to a file.
        >>> bundle.download("bundle.tar.gz")
        None

        Write to an io.BufferedWriter.
        >>> with open('bundle.tar.gz', 'wb') as file:
        >>>     bundle.download(file)
        None
        """
        ...


@runtime_checkable
class Bundles(ResourceSequence[Bundle], Protocol):
    def create(self, archive: io.BufferedReader | bytes | str) -> Bundle:
        """
        Create a bundle.

        Create a bundle from a file or memory.

        Parameters
        ----------
        archive : io.BufferedReader, bytes, or str
            Archive for bundle creation. A 'str' type assumes a relative or absolute filepath.

        Returns
        -------
        Bundle
            The created bundle.

        Raises
        ------
        TypeError
            If the input is not of type `io.BufferedReader`, `bytes`, or `str`.

        Examples
        --------
        Create a bundle from io.BufferedReader
        >>> with open('bundle.tar.gz', 'rb') as file:
        >>>     content.bundles.create(file)
        None

        Create a bundle from bytes.
        >>> with open('bundle.tar.gz', 'rb') as file:
        >>>     data: bytes = file.read()
        >>>     content.bundles.create(data)
        None

        Create a bundle from pathname.
        >>> content.bundles.create("bundle.tar.gz")
        None
        """
        ...

    def fetch(self) -> Iterable[Bundle]:
        """Fetch all bundles.

        Returns
        -------
        Iterable[Bundle]
        """
        ...

    def find(self, uid: str, /) -> Bundle:
        """Find a bundle by its identifier.

        Parameters
        ----------
        uid : str
            Identifier of the bundle to retrieve.

        Returns
        -------
        Bundle
        """
        ...

    def find_by(self, **conditions: Any) -> Bundle | None:
        """Find the first bundle matching the specified conditions.

        There is no implied ordering, so if order matters, you should specify it yourself.

        Parameters
        ----------
        **conditions : Any
            Field values the bundle must have.

        Returns
        -------
        Bundle | None
            The first bundle matching the conditions, or `None` if no match is found.
        """
        ...

    def active(self) -> Bundle | None:
        """Retrieve the active bundle.

        Requires Connect 2025.02.0 or later.

        Returns
        -------
        Bundle | None
            The currently active bundle, or None if no active bundle exists.

        Examples
        --------
        >>> client = connect.Client()
        >>> content = client.content.find(guid)
        >>> bundle = content.bundles.active()
        """
        ...


class _Bundle(_Destroyable, Bundle):
    def deploy(self) -> Task:
        path = f"v1/content/{self['content_guid']}/deploy"
        response = self._ctx.client.post(path, json={"bundle_id": self["id"]})
        result = response.json()
        return self._ctx.client.tasks.find(result["task_id"])

    def download(self, output: io.BufferedIOBase | str) -> None:
        if not isinstance(output, (io.BufferedIOBase, str)):
            raise TypeError(
                f"download() expected argument type 'io.BufferedIOBase' or 'str', but got '{type(output).__name__}'",
            )
        if isinstance(output, io.BufferedIOBase) and not output.writable():
            raise TypeError(
                f"download() expected a writable 'io.BufferedIOBase', but '{type(output).__name__}' is not writable",
            )

        path = posixpath.join(self._path, "download")
        response = self._ctx.client.get(path, stream=True)
        if isinstance(output, io.BufferedIOBase):
            for chunk in response.iter_content(chunk_size=CHUNK_SIZE):
                output.write(chunk)
        elif isinstance(output, str):
            with open(output, "wb") as file:
                for chunk in response.iter_content(chunk_size=CHUNK_SIZE):
                    file.write(chunk)


class _Bundles(_ResourceSequence, Bundles):
    _resource_class = _Bundle

    def create(self, archive: io.BufferedReader | bytes | str) -> Bundle:  # pyright: ignore[reportIncompatibleMethodOverride]
        if isinstance(archive, (io.BufferedReader, bytes)):
            data = archive
        elif isinstance(archive, str):
            with open(archive, "rb") as file:
                data = file.read()
        else:
            raise TypeError(
                f"create() expected argument type 'io.BufferedReader', 'bytes', or 'str', but got '{type(archive).__name__}'",
            )

        response = self._ctx.client.post(self._path, data=data)
        return self._to_resource(response.json())

    @requires("2025.02.0")
    def active(self) -> Bundle | None:
        return next((bundle for bundle in self if bundle.get("active", False)), None)
