"""Content resources."""

from __future__ import annotations

import os
import posixpath
import re
import time
import warnings
from dataclasses import dataclass
from functools import cached_property

from typing_extensions import (
    TYPE_CHECKING,
    Any,
    List,
    Literal,
    NotRequired,
    Optional,
    Protocol,
    Required,
    TypedDict,
    Unpack,
    overload,
)

from .bundles import Bundles, _Bundles
from .context import requires
from .env import EnvVars
from .errors import ClientError
from .jobs import _Jobs
from .oauth.associations import ContentItemAssociations, _ContentItemAssociations
from .permissions import Permissions, _Permissions
from .repository import ContentItemRepository, _ContentItemRepository
from .resources import Resource, Resources, _Destroyable, _ResourceSequence
from .schedules import Schedules, _Schedules
from .tags import _ContentItemTags
from .vanities import Vanity, _Vanity
from .variants import Variant, Variants, _Variants

if TYPE_CHECKING:
    from .context import Context
    from .jobs import Jobs
    from .packages import ContentPackages
    from .tags import ContentItemTags
    from .tasks import Task
    from .users import User


@dataclass
class Lockfile:
    """Python lockfile retrieved from Connect.

    Contains the lockfile content and metadata about the Python environment
    used to generate it. This can be used to recreate the exact Python
    environment on another machine.

    Attributes
    ----------
    generated_by : str
        The raw 'Generated-By' header value from the server response
        (e.g., "connect; python=3.11.4").
    python_version : str
        The Python version extracted from the generated_by header
        (e.g., "3.11.4").
    content : str
        The lockfile content (requirements.txt.lock format).

    Examples
    --------
    >>> content = client.content.get(guid)
    >>> lockfile = content.get_lockfile()
    >>> print(f"Python version: {lockfile.python_version}")
    >>> lockfile.write("requirements.txt.lock")
    """

    generated_by: str
    python_version: str
    text: str

    @classmethod
    def _from_response(cls, generated_by: str, text: str) -> "Lockfile":
        """Create a Lockfile from the server response.

        Parameters
        ----------
        generated_by : str
            The 'Generated-By' header value.
        text : str
            The lockfile content.

        Returns
        -------
        Lockfile
            A new Lockfile instance.

        Raises
        ------
        ValueError
            If the python version cannot be parsed from the generated_by header.
        """
        match = re.search(r"python=(\d+\.\d+\.\d+)", generated_by)
        if match is None:
            raise ValueError(
                f"Failed to parse Python version from 'Generated-By' header: {generated_by}"
            )
        python_version = match.group(1)
        return cls(generated_by=generated_by, python_version=python_version, text=text)

    def write(self, path: str) -> None:
        """Write the lockfile content to a file.

        Parameters
        ----------
        path : str
            The file path to write the lockfile to.

        Examples
        --------
        >>> lockfile = content.get_lockfile()
        >>> lockfile.write("requirements.txt.lock")
        """
        with open(path, "w") as f:
            f.write(self.text)


class _ContentItemAttrsBase(TypedDict, total=False):
    # # `name` will be set by other _Attrs classes
    # name: str

    # Content Metadata
    title: NotRequired[str]
    description: NotRequired[str]
    access_type: NotRequired[Literal["all", "acl", "logged_in"]]
    locked: NotRequired[bool]
    locked_message: NotRequired[str]
    # Timeout Settings
    connection_timeout: NotRequired[int]
    read_timeout: NotRequired[int]
    init_timeout: NotRequired[int]
    idle_timeout: NotRequired[int]
    # Process and Resource Limits
    max_processes: NotRequired[int]
    min_processes: NotRequired[int]
    max_conns_per_process: NotRequired[int]
    load_factor: NotRequired[float]
    cpu_request: NotRequired[float]
    cpu_limit: NotRequired[float]
    memory_request: NotRequired[int]
    memory_limit: NotRequired[int]
    amd_gpu_limit: NotRequired[int]
    nvidia_gpu_limit: NotRequired[int]
    # Bundle info
    content_category: NotRequired[str]
    parameterized: NotRequired[bool]
    cluster_name: NotRequired[str]
    image_name: NotRequired[str]
    default_image_name: NotRequired[str]
    default_r_environment_management: NotRequired[bool]
    default_py_environment_management: NotRequired[bool]
    service_account_name: NotRequired[str]
    r_version: NotRequired[str]
    r_environment_management: NotRequired[bool]
    py_version: NotRequired[str]
    py_environment_management: NotRequired[bool]
    quarto_version: NotRequired[str]
    # Execution Settings
    run_as: NotRequired[str]
    run_as_current_user: NotRequired[bool]
    created_time: NotRequired[str]
    last_deployed_time: NotRequired[str]
    bundle_id: NotRequired[str]
    app_mode: NotRequired[str]
    content_url: NotRequired[str]
    dashboard_url: NotRequired[str]
    app_role: NotRequired[Literal["owner", "editor", "viewer", "none"]]
    vanity_url: NotRequired[str]
    tags: NotRequired[List[dict]]
    owner: NotRequired[dict]
    id: NotRequired[str]
    extension: NotRequired[bool]


class _ContentItemAttrsNotRequired(_ContentItemAttrsBase):
    name: NotRequired[str]
    owner_guid: NotRequired[str]


class _ContentItemAttrsCreate(_ContentItemAttrsBase):
    name: NotRequired[str]
    # owner_guid is not supported


class _CreateVanity(TypedDict):
    path: Required[str]
    force: NotRequired[bool]


class ContentItemOAuth(Protocol):
    """The OAuth settings of a content item."""

    @property
    def associations(self) -> ContentItemAssociations:
        """The OAuth integrations associated with the content item.

        Returns
        -------
        ContentItemAssociations
        """
        ...


class ContentItem(Resource, Protocol):
    """A content item.

    The content object models all the "things" you may deploy to Posit
    Connect. This includes Shiny applications, R Markdown documents, Jupyter notebooks,
    Plumber APIs, FastAPI and Flask APIs, Python apps, plots, and pins.

    The `app_mode` field specifies the type of content represented by this item
    and defines its runtime model.

    * Active content, such as apps and APIs, executes on demand as requests arrive.
    * Reports render from source to output HTML. This rendering can occur based on a
      schedule or when explicitly triggered. It is *not* on each visit. Viewers of this type of
      content see a previously rendered result.
    * Static content is presented to viewers in its deployed form.

    The fields `bundle_id`, `app_mode`, `content_category`, `parameterized`, `cluster_name`,
    `image_name`, `r_version`, `r_environment_management`, `py_version`,
    `py_environment_management`, and `quarto_version` are computed as a consequence of a <a
    href="#post-/v1/content/-guid-/deploy">POST /v1/content/{guid}/deploy</a> deployment
    operation.

    A content item is read as a mapping of its fields, for example `content["name"]`.

    Notes
    -----
    The fields of a content item:

    * `guid` (str): The unique identifier of this content item.
    * `name` (str): A simple, URL-friendly identifier. Allows alpha-numeric characters, hyphens ("-"), and underscores ("_").
    * `title` (str): The title of this content.
    * `description` (str): A rich description of this content.
    * `access_type` (Literal['all', 'acl', 'logged_in']): Access type describes how this content manages its viewers. The value `all` is the most permissive; any visitor to Posit Connect will be able to view this content. The value `logged_in` indicates that all Posit Connect accounts may view the content. The `acl` value lets specifically enumerated users and groups view the content. Users configured as collaborators may always view content.
    * `locked` (bool): Whether or not the content is locked.
    * `locked_message` (str): A custom message that is displayed by the content item when locked. It is possible to format this message using Markdown.
    * `connection_timeout` (int): Maximum number of seconds allowed without data sent or received across a client connection. A value of `0` means connections will never time-out (not recommended). When `null`, the default `Scheduler.ConnectionTimeout` is used. Applies only to content types that are executed on demand.
    * `read_timeout` (int): Maximum number of seconds allowed without data received from a client connection. A value of `0` means a lack of client (browser) interaction never causes the connection to close. When `null`, the default `Scheduler.ReadTimeout` is used. Applies only to content types that are executed on demand.
    * `init_timeout` (int): The maximum number of seconds allowed for an interactive application to start. Posit Connect must be able to connect to a newly launched application before this threshold has elapsed. When `null`, the default `Scheduler.InitTimeout` is used. Applies only to content types that are executed on demand.
    * `idle_timeout` (int): The maximum number of seconds a worker process for an interactive application to remain alive after it goes idle (no active connections). When `null`, the default `Scheduler.IdleTimeout` is used. Applies only to content types that are executed on demand.
    * `max_processes` (int): Specifies the total number of concurrent processes allowed for a single interactive application per Posit Connect node. When `null`, the default `Scheduler.MaxProcesses` is used. Applies only to content types that are executed on demand.
    * `min_processes` (int): Specifies the minimum number of concurrent processes allowed for a single interactive application per Posit Connect node. When `null`, the default `Scheduler.MinProcesses` is used. Applies only to content types that are executed on demand.
    * `max_conns_per_process` (int): Specifies the maximum number of client connections allowed to an individual process. Incoming connections which will exceed this limit are routed to a new process or rejected. When `null`, the default `Scheduler.MaxConnsPerProcess` is used. Applies only to content types that are executed on demand.
    * `load_factor` (float): Controls how aggressively new processes are spawned. When `null`, the default `Scheduler.LoadFactor` is used. Applies only to content types that are executed on demand.
    * `cpu_request` (float): The minimum amount of compute power this content needs when executing or rendering, expressed in ["CPU Units"](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/#meaning-of-cpu), where 1.0 unit is equivalent to 1 physical or virtual core. Fractional values are allowed. This is used when running in an off-host execution configuration to determine where the content should be run. When `null`, the default `Scheduler.CPURequest` is used.
    * `cpu_limit` (float): The maximum amount of compute power this content will be allowed to consume when executing or rendering, expressed in ["CPU Units"](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/#meaning-of-cpu), where 1.0 unit is equivalent to 1 physical or virtual core. Fractional values are allowed. This is used when running in an off-host execution configuration. If the process tries to use more CPU than allowed, it will be throttled. When `null`, the default `Scheduler.CPULimit` is used.
    * `memory_request` (int): The minimum amount of RAM this content needs when executing or rendering, expressed in bytes. This is used when running in an off-host execution configuration to determine where the content should be run. When `null`, the default `Scheduler.MemoryRequest` is used.
    * `memory_limit` (int): The maximum amount of RAM this content will be allowed to consume when executing or rendering, expressed in bytes. If the process tries to use more memory than allowed, it will be terminated. When `null`, the default `Scheduler.MemoryLimit` is used.
    * `amd_gpu_limit` (int): The number of AMD GPUs that will be [allocated by Kubernetes](https://kubernetes.io/docs/tasks/manage-gpus/scheduling-gpus/) to run this content. This is used when running in an off-host execution configuration. When `null`, the default `Scheduler.AMDGPULimit` is used. This setting can not exceed `Scheduler.MaxAMDGPULimit`.
    * `nvidia_gpu_limit` (int): The number of NVIDIA GPUs that will be [allocated by Kubernetes](https://kubernetes.io/docs/tasks/manage-gpus/scheduling-gpus/) to run this content. This is used when running in an off-host execution configuration. When `null`, the default `Scheduler.NvidiaGPULimit` is used. This setting can not exceed `Scheduler.MaxNvidiaGPULimit`.
    * `created_time` (str): The timestamp (RFC3339) indicating when this content was created.
    * `last_deployed_time` (str): The timestamp (RFC3339) indicating when this content last had a successful bundle deployment performed.
    * `bundle_id` (str): The identifier for the active deployment bundle. Automatically assigned upon the successful deployment of that bundle.
    * `app_mode` (Literal['api', 'jupyter-static', 'jupyter-voila', 'python-api', 'python-bokeh', 'python-dash', 'python-fastapi', 'python-shiny', 'python-streamlit', 'quarto-shiny', 'quarto-static', 'rmd-shiny', 'rmd-static', 'shiny', 'static', 'tensorflow-saved-model', 'unknown']): The runtime model for this content. Has a value of `unknown` before data is deployed to this item. Automatically assigned upon the first successful bundle deployment.
    * `content_category` (str): Describes the specialization of the content runtime model. Automatically assigned upon the first successful bundle deployment.
    * `parameterized` (bool): True when R Markdown rendered content allows parameter configuration. Automatically assigned upon the first successful bundle deployment. Applies only to content with an `app_mode` of `rmd-static`.
    * `cluster_name` (str): The location where this content runs. Content running on the same server as Connect will have either a `null` value or the string "Local". Gives the name of the cluster when run external to the Connect host. A `null` value is returned when the client does not have sufficient rights to see this information.
    * `image_name` (str): The location where this content runs. Content running on the same server as Connect will have either a `null` value or the string "Local". References the name of the target image when content runs in a clustered environment such as Kubernetes. A `null` value is returned when the client does not have sufficient rights to see this information.
    * `default_image_name` (str): The default image that will be used when none is defined by the bundle's manifest. A specific image may be selected by setting the `environment.image` field in the manifest. If no image is selected by the manifest file, then the `default_image_name` is used. If a target image is not defined by the manifest, and no `default_image_name` is configured, then Connect will select an image from the list of configured execution environments. A `null` value is returned when the client does not have sufficient rights to see this information. Use the `/v1/environments` API endpoints to determine which environments are available for content execution.
    * `default_r_environment_management` (bool): Indicates whether or not Connect should create and manage an R environment (installing required packages) for this content. When `null`, Connect makes this determination based on the server configuration. A `null` value is also returned when the client does not have sufficient rights to see this information. This value is ignored if the server setting `Applications.DefaultEnvironmentManagementSelection` is disabled.
    * `default_py_environment_management` (bool): Indicates whether or not Connect should create and manage a Python environment (installing required packages) for this content. When `null`, Connect makes this determination based on the server configuration. A `null` value is also returned when the client does not have sufficient rights to see this information. This value is ignored if the server setting `Applications.DefaultEnvironmentManagementSelection` is disabled.
    * `service_account_name` (str): The name of the Kubernetes service account that is used to run a particular piece of content. It must adhere to valid Kubernetes service account naming rules. Connect must be configured to run with `Launcher.Enabled = true`, `Launcher.Kubernetes = true` and `Launcher.KubernetesContentServiceAccountSelection = true` for this value to be applied. It will have precedence over the `Launcher.KubernetesDefaultServiceAccount` that may be set in the configuration for Connect. If this value is defined and Connect is configured with `Launcher.KubernetesContentServiceAccountSelection = false` an error will be returned. Only administrators and publishers can view this value. Only administrators can set or change this value.
    * `r_version` (str): The of R interpreter associated with this content. A `null` value represents that R is not used by this content, that the content has not been prepared for execution, or that the client does not have sufficient rights to see this information. Automatically assigned upon the successful deployment of a bundle.
    * `r_environment_management` (bool): Indicates whether or not Connect is managing an R environment and has installed the required packages for this content. A `null` value represents that R is not used by this content, that the content has not been prepared for execution, or that the client does not have sufficient rights to see this information. Automatically assigned upon the successful deployment of a bundle.
    * `py_version` (str): The version of Python associated with this content. A `null` value represents that Python is not used by this content, that the content has not been prepared for execution, or that the client does not have sufficient rights to see this information. Automatically assigned upon the successful deployment of a bundle.
    * `py_environment_management` (bool): Indicates whether or not Connect is managing a Python environment and has installed the required packages for this content. A `null` value represents that Python is not used by this content, that the content has not been prepared for execution, or that the client does not have sufficient rights to see this information. Automatically assigned upon the successful deployment of a bundle.
    * `quarto_version` (str): The version of Quarto associated with this content. A `null` represents that Quarto is not used by this content, that the content has not been prepared for execution, or that the client does not have sufficient rights to see this information. Automatically assigned upon the successful deployment of a bundle.
    * `run_as` (str): The UNIX user that executes this content. When `null`, the default `Applications.RunAs` is used. Applies only to executable content types - not `static`.
    * `run_as_current_user` (bool): Indicates that Connect should run processes for this content item under the Unix account of the user who visits it. Content accessed anonymously will continue to run as the specified `run_as` user. Connect must be configured to use PAM authentication with the server settings `Applications.RunAsCurrentUser = true` and `PAM.ForwardPassword = true`. This setting has no effect for other authentication types. This setting only applies to application content types (Shiny, Dash, Streamlit, and Bokeh).
    * `owner_guid` (str): The unique identifier of the user who owns this content item.
    * `content_url` (str): The URL associated with this content. Computed from the associated GUID for this content.
    * `dashboard_url` (str): The URL within the Connect dashboard where this content can be configured. Computed from the GUID for this content.
    * `app_role` (Literal['owner', 'editor', 'viewer', 'none']): The relationship of the accessing user to this content. A value of `owner` is returned for the content owner. `editor` indicates a collaborator. The `viewer` value is given to users who are permitted to view the content. A `none` role is returned for administrators who cannot view the content but are permitted to view its configuration. Computed at the time of the request.
    * `vanity_url` (str): The vanity URL associated with this content item. Included in responses when the vanity URL is set and `include=vanity_url` is provided.
    * `tags` (List[Tag]): Tags associated with this content item. Included in responses when `include=tags` is provided.
    * `owner` (dict): Basic details about the owner of this content item. Included in responses when `include=owner` is provided.
    * `id` (str): The internal numeric identifier of this content item.
    * `extension` (bool): Whether the content is a Connect Extension.
    """

    def update(self, **attrs: Unpack[_ContentItemAttrsNotRequired]) -> None:
        """Update the content item.

        Parameters
        ----------
        name : str
            URL-friendly identifier. Allows alphanumeric characters, hyphens ("-"), and underscores ("_").
        title : str, optional
            Content title. Default is None.
        description : str, optional
            Content description. Default is None.
        access_type : Literal['all', 'acl', 'logged_in'], optional
            How content manages viewers. Default is 'acl'. Options: 'all', 'logged_in', 'acl'.
        owner_guid : str, optional
            The unique identifier of the user who owns this content item. Default is None.
        connection_timeout : int, optional
            Max seconds without data exchange. Default is None. Falls back to server setting 'Scheduler.ConnectionTimeout'.
        read_timeout : int, optional
            Max seconds without data received. Default is None. Falls back to server setting 'Scheduler.ReadTimeout'.
        init_timeout : int, optional
            Max startup time for interactive apps. Default is None. Falls back to server setting 'Scheduler.InitTimeout'.
        idle_timeout : int, optional
            Max idle time before process termination. Default is None. Falls back to server setting 'Scheduler.IdleTimeout'.
        max_processes : int, optional
            Max concurrent processes allowed. Default is None. Falls back to server setting 'Scheduler.MaxProcesses'.
        min_processes : int, optional
            Min concurrent processes required. Default is None. Falls back to server setting 'Scheduler.MinProcesses'.
        max_conns_per_process : int, optional
            Max client connections per process. Default is None. Falls back to server setting 'Scheduler.MaxConnsPerProcess'.
        load_factor : float, optional
            Aggressiveness in spawning new processes (0.0 - 1.0). Default is None. Falls back to server setting 'Scheduler.LoadFactor'.
        cpu_request : float, optional
            Min CPU units required (1 unit = 1 core). Default is None. Falls back to server setting 'Scheduler.CPURequest'.
        cpu_limit : float, optional
            Max CPU units allowed. Default is None. Falls back to server setting 'Scheduler.CPULimit'.
        memory_request : int, optional
            Min memory (bytes) required. Default is None. Falls back to server setting 'Scheduler.MemoryRequest'.
        memory_limit : int, optional
            Max memory (bytes) allowed. Default is None. Falls back to server setting 'Scheduler.MemoryLimit'.
        amd_gpu_limit : int, optional
            Number of AMD GPUs allocated. Default is None. Falls back to server setting 'Scheduler.AMDGPULimit'.
        nvidia_gpu_limit : int, optional
            Number of NVIDIA GPUs allocated. Default is None. Falls back to server setting 'Scheduler.NvidiaGPULimit'.
        run_as : str, optional
            UNIX user to execute the content. Default is None. Falls back to server setting 'Applications.RunAs'.
        run_as_current_user : bool, optional
            Run process as the visiting user (for app content). Default is False.
        default_image_name : str, optional
            Default image for execution if not defined in the bundle. Default is None.
        default_r_environment_management : bool, optional
            Manage R environment for the content. Default is None.
        default_py_environment_management : bool, optional
            Manage Python environment for the content. Default is None.
        service_account_name : str, optional
            Kubernetes service account name for running content. Default is None.

        Returns
        -------
        None
        """
        ...

    def destroy(self) -> None:
        """Destroy the content item.

        Warnings
        --------
        This operation is irreversible.
        """
        ...

    def deploy(self) -> Task:
        """Deploy the content.

        Spawns an asynchronous task, which activates the latest bundle.

        Returns
        -------
        Task
            The task for the deployment.

        Examples
        --------
        >>> task = content.deploy()
        >>> task.wait_for()
        None
        """
        ...

    def render(self) -> Task:
        """Render the content.

        Submit a render request to the server for the content. After submission, the server executes an asynchronous process to render the content. This is useful when content is dependent on external information, such as a dataset.

        See Also
        --------
        restart

        Examples
        --------
        >>> render()
        """
        ...

    def restart(self) -> None:
        """Mark for restart.

        Sends a restart request to the server for the content. Once submitted, the server performs an asynchronous process to restart the content. This is particularly useful when the content relies on external information loaded into application memory, such as datasets. Additionally, restarting can help clear memory leaks or reduce excessive memory usage that might build up over time.

        See Also
        --------
        render

        Examples
        --------
        >>> restart()
        """
        ...

    @property
    def is_interactive(self) -> bool:
        """Whether the content runs on demand, such as an application or an API."""
        ...

    @property
    def is_rendered(self) -> bool:
        """Whether the content is rendered from source, such as a Quarto or R Markdown document."""
        ...

    @property
    def owner(self) -> User:
        """The user who owns the content item.

        The user is found by the content item's `owner_guid`, which costs one request per
        access. The `owner` field, `content["owner"]`, is separate: it holds the basic
        details Connect sends when the content item is requested with `include=owner`.

        Returns
        -------
        User
        """
        ...

    @property
    def oauth(self) -> ContentItemOAuth:
        """The OAuth settings of the content item.

        Returns
        -------
        ContentItemOAuth

        Examples
        --------
        >>> content.oauth.associations
        """
        ...

    @property
    def vanity(self) -> Vanity | None:
        """The vanity of the content item, or `None` if it has none.

        Each access asks Connect, so the result is never stale.

        Returns
        -------
        Vanity | None

        Examples
        --------
        >>> vanity = content.vanity
        >>> if vanity:
        ...     print(vanity["path"])
        ...     vanity.destroy()

        See Also
        --------
        create_vanity
        """
        ...

    def create_vanity(self, **kwargs: Unpack[_CreateVanity]) -> Vanity:
        """Create a vanity.

        Parameters
        ----------
        path : str, required
            The path for the vanity.
        force : bool, not required
            Whether to force the creation of the vanity. When True, any other vanity with the same path will be deleted.

        Returns
        -------
        Vanity

        Warnings
        --------
        If setting force=True, the destroy operation performed on the other vanity is irreversible.

        Note
        ----
        This action requires owner or administrator privileges.
        """
        ...

    @property
    def repository(self) -> ContentItemRepository | None:
        """The Git repository of the content item, or `None` if it has none.

        Each access asks Connect, so the result is never stale.

        Returns
        -------
        ContentItemRepository | None

        See Also
        --------
        create_repository
        """
        ...

    @overload
    def create_repository(
        self,
        /,
        *,
        repository: Optional[str] = None,
        branch: str = "main",
        directory: str = ".",
        polling: bool = True,
    ) -> ContentItemRepository: ...

    @overload
    def create_repository(self, /, **attributes) -> ContentItemRepository: ...

    def create_repository(self, /, **attributes) -> ContentItemRepository:
        """Create repository.

        Parameters
        ----------
        repository : str
            URL for the respository.
        branch : str, optional
            The tracked Git branch. Default is 'main'.
        directory : str, optional
            Directory containing the content. Default is '.'.
        polling : bool, optional
            Indicates that the Git repository is regularly polled. Default is True.

        Returns
        -------
        ContentItemRepository

        Notes
        -----
        Connect versions before 2026.12.0 turn polling on after the first successful
        deployment, even when ``polling=False`` is given here.
        """
        ...

    @property
    def bundles(self) -> Bundles:
        """The bundles of the content item.

        Returns
        -------
        Bundles
        """
        ...

    @property
    def environment_variables(self) -> EnvVars:
        """The environment variables of the content item.

        Returns
        -------
        EnvVars
        """
        ...

    @property
    def permissions(self) -> Permissions:
        """The permissions of the content item.

        Returns
        -------
        Permissions
        """
        ...

    @property
    def tags(self) -> ContentItemTags:
        """The tags of the content item.

        Returns
        -------
        ContentItemTags
        """
        ...

    @property
    def jobs(self) -> Jobs:
        """The jobs of the content item.

        Returns
        -------
        Jobs
        """
        ...

    @property
    def packages(self) -> ContentPackages:
        """The packages installed for the content item.

        Requires Connect 2024.11.0 or later.

        Returns
        -------
        ContentPackages

        Raises
        ------
        RuntimeError
            If the Connect server version is older than 2024.11.0.
        """
        ...

    @property
    def schedule(self) -> Schedules:
        """The render schedule of the content's default variant.

        The sequence holds zero or one schedules. The first access resolves the
        content's default variant, which requires a request to the server; the
        variant is cached on this content item. Each access returns a new
        sequence, which reads the schedule from the server on first use.

        Warnings
        --------
        The schedule API is experimental and may change in future releases.
        Accessing this property emits a `FutureWarning`.

        Returns
        -------
        Schedules

        Raises
        ------
        ValueError
            If the content's application mode does not support rendering, and
            therefore cannot be scheduled.

        Examples
        --------
        ```python
        from posit import connect

        client = connect.Client()
        content = client.content.get("CONTENT_GUID_HERE")

        # Read the current schedule, if any
        schedule = next(iter(content.schedule), None)

        # Render every Monday and Wednesday
        content.schedule.create(type="dayofweek", days=["monday", "wednesday"])

        # Destroy the schedule
        for schedule in content.schedule:
            schedule.destroy()
        ```
        """
        ...

    def get_lockfile(self) -> Lockfile:
        """Get the Python lockfile for the content's active bundle.

        Returns the Python lockfile (requirements.txt.lock) that describes the
        exact Python packages installed in Connect's managed Python environment
        for this content. The lockfile can be used to recreate the same Python
        environment elsewhere using pip or uv.

        The content must have a managed Python environment
        (py_environment_management enabled).

        Returns
        -------
        Lockfile
            A Lockfile object containing the lockfile content and metadata,
            including the Python version used to generate the lockfile.

        Raises
        ------
        RuntimeError
            If the Connect server version is older than 2025.12.0.
        ValueError
            If the server response is missing the 'Generated-By' header or
            if the Python version cannot be parsed from it.
        requests.HTTPError
            If the content does not use Python, does not have environment
            management enabled, or if the lockfile does not exist.

        Examples
        --------
        >>> content = client.content.get(guid)
        >>> lockfile = content.get_lockfile()
        >>> print(f"Python {lockfile.python_version}")
        >>> print(lockfile.content)
        >>> lockfile.write("requirements.txt.lock")
        """
        ...


class _ContentItemOAuth(ContentItemOAuth):
    def __init__(self, ctx: Context, path: str) -> None:
        self._ctx = ctx
        self._path = path

    @property
    def associations(self) -> ContentItemAssociations:
        path = posixpath.join(self._path, "integrations/associations")
        return _ContentItemAssociations(self._ctx, path, uid="oauth_integration_guid")


class _ContentItem(_Destroyable, ContentItem):
    def update(self, **attrs: Unpack[_ContentItemAttrsNotRequired]) -> None:  # pyright: ignore[reportIncompatibleMethodOverride]
        response = self._ctx.client.patch(self._path, json=attrs)
        self._refresh(response.json())

    def _refresh(self, fields: dict) -> None:
        dict.update(self, **fields)

    def deploy(self) -> Task:
        path = posixpath.join(self._path, "deploy")
        response = self._ctx.client.post(path, json={"bundle_id": None})
        result = response.json()
        return self._ctx.client.tasks.find(result["task_id"])

    def render(self) -> Task:
        self.update()

        if self.is_rendered:
            return self._default_variant.render()
        else:
            raise ValueError(
                f"Render not supported for this application mode: {self['app_mode']}. Did you need to use the 'restart()' method instead? Note that some application modes do not support 'render()' or 'restart()'.",
            )

    def restart(self) -> None:
        self.update()

        if self.is_interactive:
            unix_epoch_in_seconds = str(int(time.time()))
            key = f"_CONNECT_RESTART_TMP_{unix_epoch_in_seconds}"
            self.environment_variables.create(key, unix_epoch_in_seconds)
            self.environment_variables.delete(key)
            # GET via the base Connect URL to force create a new worker thread.
            path = f"../content/{self['guid']}"
            self._ctx.client.get(path)
            return None
        else:
            raise ValueError(
                f"Restart not supported for this application mode: {self['app_mode']}. Did you need to use the 'render()' method instead? Note that some application modes do not support 'render()' or 'restart()'.",
            )

    @property
    def is_interactive(self) -> bool:
        return self["app_mode"] in {
            "api",
            "jupyter-voila",
            "python-api",
            "python-bokeh",
            "python-dash",
            "python-fastapi",
            "python-shiny",
            "python-streamlit",
            "quarto-shiny",
            "rmd-shiny",
            "shiny",
            "tensorflow-saved-model",
        }

    @property
    def is_rendered(self) -> bool:
        return self["app_mode"] in {
            "rmd-static",
            "jupyter-static",
            "quarto-static",
        }

    @property
    def owner(self) -> User:
        return self._ctx.client.users.find(self["owner_guid"])

    @property
    def oauth(self) -> ContentItemOAuth:
        return _ContentItemOAuth(self._ctx, posixpath.join(self._path, "oauth"))

    def _find_child(self, path: str) -> dict | None:
        try:
            return self._ctx.client.get(path).json()
        except ClientError as e:
            if e.http_status == 404:
                return None
            raise

    @property
    def vanity(self) -> Vanity | None:
        path = posixpath.join(self._path, "vanity")
        result = self._find_child(path)
        return None if result is None else _Vanity(self._ctx, path, **result)

    def create_vanity(self, **kwargs: Unpack[_CreateVanity]) -> Vanity:
        path = posixpath.join(self._path, "vanity")
        response = self._ctx.client.put(path, json=kwargs)
        return _Vanity(self._ctx, path, **response.json())

    @property
    def repository(self) -> ContentItemRepository | None:
        path = posixpath.join(self._path, "repository")
        result = self._find_child(path)
        return None if result is None else _ContentItemRepository(self._ctx, path, **result)

    def create_repository(self, /, **attributes) -> ContentItemRepository:
        path = posixpath.join(self._path, "repository")
        response = self._ctx.client.put(path, json={"polling": True, **attributes})
        return _ContentItemRepository(self._ctx, path, **response.json())

    @property
    def bundles(self) -> Bundles:
        path = posixpath.join(self._path, "bundles")
        return _Bundles(self._ctx, path, uid="id")

    @property
    def environment_variables(self) -> EnvVars:
        return EnvVars(self._ctx, self["guid"])

    @property
    def permissions(self) -> Permissions:
        path = posixpath.join(self._path, "permissions")
        return _Permissions(self._ctx, path, uid="id")

    @property
    def tags(self) -> ContentItemTags:
        path = posixpath.join(self._path, "tags")
        return _ContentItemTags(self._ctx, path, tags_path="v1/tags")

    @property
    def jobs(self) -> Jobs:
        path = posixpath.join(self._path, "jobs")
        return _Jobs(self._ctx, path, uid="key")

    @property
    @requires(version="2024.11.0")
    def packages(self) -> ContentPackages:
        path = posixpath.join(self._path, "packages")
        return _ResourceSequence(self._ctx, path, uid="name")

    @property
    def _variants(self) -> Variants:
        return _Variants(self._ctx, f"applications/{self['guid']}/variants")

    @property
    def _default_variant(self) -> Variant:
        variants = [variant for variant in self._variants if variant["is_default"]]
        if len(variants) != 1:
            raise RuntimeError(
                f"Found {len(variants)} default variants. Expected 1. This is indicative of a corrupted state.",
            )
        return variants[0]

    @cached_property
    def _schedule_variant(self) -> Variant:
        return self._default_variant

    @property
    def schedule(self) -> Schedules:
        if self["app_mode"] == "unknown":
            # "unknown" is the application mode until a deploy completes, so this
            # record may predate its deploy; refresh before deciding.
            response = self._ctx.client.get(self._path)
            self._refresh(response.json())
        if not self.is_rendered:
            raise ValueError(
                f"Scheduling is not supported for this application mode: {self['app_mode']}. "
                "Schedules require rendered content, such as R Markdown, Jupyter, or Quarto documents.",
            )
        variant = self._schedule_variant
        warnings.warn(
            "The schedule API is experimental and may change in future releases.",
            FutureWarning,
            stacklevel=2,
        )
        return _Schedules(
            self._ctx,
            posixpath.join(variant._path, "schedules"),
            app_id=variant["app_id"],
            variant_id=variant["id"],
        )

    @requires(version="2025.12.0")
    def get_lockfile(self) -> Lockfile:
        path = posixpath.join(self._path, "lockfile")
        response = self._ctx.client.get(path)
        generated_by = response.headers.get("Generated-By")
        if generated_by is None:
            raise ValueError("Server response missing 'Generated-By' header.")
        return Lockfile._from_response(generated_by, response.text)


def _to_content_item(ctx: Context, result: dict) -> ContentItem:
    return _ContentItem(ctx, f"v1/content/{result['guid']}", **result)


class Content(Resources):
    """Content resource.

    Parameters
    ----------
    config : Config
        Configuration object.
    session : Session
        Requests session object.
    owner_guid : str, optional
        Content item owner identifier. Filters results to those owned by a specific user (the default is None, which implies not filtering results on owner identifier).
    """

    def __init__(
        self,
        ctx: Context,
        *,
        owner_guid: str | None = None,
    ) -> None:
        super().__init__(ctx)
        self.owner_guid = owner_guid
        self._ctx = ctx

    def count(self) -> int:
        """Count the number of content items.

        Returns
        -------
        int
        """
        return len(self.find())

    def create(
        self,
        **attrs: Unpack[_ContentItemAttrsCreate],
    ) -> ContentItem:
        """Create content.

        Parameters
        ----------
        name : str
            URL-friendly identifier. Allows alphanumeric characters, hyphens ("-"), and underscores ("_").
        title : str, optional
            Content title. Default is None.
        description : str, optional
            Content description. Default is None.
        access_type : Literal['all', 'acl', 'logged_in'], optional
            How content manages viewers. Default is 'acl'. Options: 'all', 'logged_in', 'acl'.
        connection_timeout : int, optional
            Max seconds without data exchange. Default is None. Falls back to server setting 'Scheduler.ConnectionTimeout'.
        read_timeout : int, optional
            Max seconds without data received. Default is None. Falls back to server setting 'Scheduler.ReadTimeout'.
        init_timeout : int, optional
            Max startup time for interactive apps. Default is None. Falls back to server setting 'Scheduler.InitTimeout'.
        idle_timeout : int, optional
            Max idle time before process termination. Default is None. Falls back to server setting 'Scheduler.IdleTimeout'.
        max_processes : int, optional
            Max concurrent processes allowed. Default is None. Falls back to server setting 'Scheduler.MaxProcesses'.
        min_processes : int, optional
            Min concurrent processes required. Default is None. Falls back to server setting 'Scheduler.MinProcesses'.
        max_conns_per_process : int, optional
            Max client connections per process. Default is None. Falls back to server setting 'Scheduler.MaxConnsPerProcess'.
        load_factor : float, optional
            Aggressiveness in spawning new processes (0.0 - 1.0). Default is None. Falls back to server setting 'Scheduler.LoadFactor'.
        cpu_request : float, optional
            Min CPU units required (1 unit = 1 core). Default is None. Falls back to server setting 'Scheduler.CPURequest'.
        cpu_limit : float, optional
            Max CPU units allowed. Default is None. Falls back to server setting 'Scheduler.CPULimit'.
        memory_request : int, optional
            Min memory (bytes) required. Default is None. Falls back to server setting 'Scheduler.MemoryRequest'.
        memory_limit : int, optional
            Max memory (bytes) allowed. Default is None. Falls back to server setting 'Scheduler.MemoryLimit'.
        amd_gpu_limit : int, optional
            Number of AMD GPUs allocated. Default is None. Falls back to server setting 'Scheduler.AMDGPULimit'.
        nvidia_gpu_limit : int, optional
            Number of NVIDIA GPUs allocated. Default is None. Falls back to server setting 'Scheduler.NvidiaGPULimit'.
        run_as : str, optional
            UNIX user to execute the content. Default is None. Falls back to server setting 'Applications.RunAs'.
        run_as_current_user : bool, optional
            Run process as the visiting user (for app content). Default is False.
        default_image_name : str, optional
            Default image for execution if not defined in the bundle. Default is None.
        default_r_environment_management : bool, optional
            Manage R environment for the content. Default is None.
        default_py_environment_management : bool, optional
            Manage Python environment for the content. Default is None.
        service_account_name : str, optional
            Kubernetes service account name for running content. Default is None.
        **attributes : Any
            Additional attributes.

        Returns
        -------
        ContentItem
        """
        response = self._ctx.client.post("v1/content", json=attrs)
        return _to_content_item(self._ctx, response.json())

    @overload
    def find(
        self,
        *,
        name: Optional[str] = None,
        owner_guid: Optional[str] = None,
        include: Optional[
            Literal["owner", "tags", "vanity_url"] | list[Literal["owner", "tags", "vanity_url"]]
        ] = None,
    ) -> List[ContentItem]:
        """Find content matching the specified criteria.

        **Applies to Connect versions 2024.06.0 and later.**

        Parameters
        ----------
        name : str, optional
            The content name specified at creation; unique within the owner's account.
        owner_guid : str, optional
            The UUID of the content owner.
        include : str or list of str, optional
            Additional details to include in the response. Allowed values: 'owner', 'tags', 'vanity_url'.

        Returns
        -------
        List[ContentItem]
            List of matching content items.

        Note
        ----
        Specifying both `name` and `owner_guid` returns at most one content item due to uniqueness.
        """

    @overload
    def find(
        self,
        *,
        name: Optional[str] = None,
        owner_guid: Optional[str] = None,
        include: Optional[Literal["owner", "tags"] | list[Literal["owner", "tags"]]] = None,
    ) -> List[ContentItem]:
        """Find content matching the specified criteria.

        **Applies to Connect versions prior to 2024.06.0.**

        Parameters
        ----------
        name : str, optional
            The content name specified at creation; unique within the owner's account.
        owner_guid : str, optional
            The UUID of the content owner.
        include : str or list of str, optional
            Additional details to include in the response. Allowed values: 'owner', 'tags'.

        Returns
        -------
        List[ContentItem]
            List of matching content items.

        Note
        ----
        Specifying both `name` and `owner_guid` returns at most one content item due to uniqueness.
        """

    @overload
    def find(self, include: Optional[str | list[Any]], **conditions) -> List[ContentItem]: ...

    def find(self, include: Optional[str | list[Any]] = None, **conditions) -> List[ContentItem]:
        """Find content matching the specified conditions.

        Returns
        -------
        List[ContentItem]
        """
        if isinstance(include, list):
            include = ",".join(include)

        if include is not None:
            conditions["include"] = include

        if self.owner_guid:
            conditions["owner_guid"] = self.owner_guid

        response = self._ctx.client.get("v1/content", params=conditions)
        return [_to_content_item(self._ctx, result) for result in response.json()]

    def find_by(
        self,
        **attrs: Unpack[_ContentItemAttrsNotRequired],
    ) -> Optional[ContentItem]:
        """Find the first content record matching the specified attributes.

        There is no implied ordering so if order matters, you should find it yourself.

        Parameters
        ----------
        name : str, optional
            URL-friendly identifier. Allows alphanumeric characters, hyphens ("-"), and underscores ("_").
        title : str, optional
            Content title. Default is None
        description : str, optional
            Content description.
        access_type : Literal['all', 'acl', 'logged_in'], optional
            How content manages viewers.
        owner_guid : str, optional
            The unique identifier of the user who owns this content item.
        connection_timeout : int, optional
            Max seconds without data exchange.
        read_timeout : int, optional
            Max seconds without data received.
        init_timeout : int, optional
            Max startup time for interactive apps.
        idle_timeout : int, optional
            Max idle time before process termination.
        max_processes : int, optional
            Max concurrent processes allowed.
        min_processes : int, optional
            Min concurrent processes required.
        max_conns_per_process : int, optional
            Max client connections per process.
        load_factor : float, optional
            Aggressiveness in spawning new processes (0.0 - 1.0).
        cpu_request : float, optional
            Min CPU units required (1 unit = 1 core).
        cpu_limit : float, optional
            Max CPU units allowed.
        memory_request : int, optional
            Min memory (bytes) required.
        memory_limit : int, optional
            Max memory (bytes) allowed.
        amd_gpu_limit : int, optional
            Number of AMD GPUs allocated.
        nvidia_gpu_limit : int, optional
            Number of NVIDIA GPUs allocated.
        run_as : str, optional
            UNIX user to execute the content.
        run_as_current_user : bool, optional
            Run process as the visiting user (for app content). Default is False.
        default_image_name : str, optional
            Default image for execution if not defined in the bundle.
        default_r_environment_management : bool, optional
            Manage R environment for the content.
        default_py_environment_management : bool, optional
            Manage Python environment for the content.
        service_account_name : str, optional
            Kubernetes service account name for running content.

        Returns
        -------
        Optional[ContentItem]

        Examples
        --------
        >>> find_by(name="example-content-name")
        """
        attr_items = attrs.items()
        results = self.find()
        results = (
            result for result in results if all(item in result.items() for item in attr_items)
        )
        return next(results, None)

    @overload
    def find_one(
        self,
        *,
        name: Optional[str] = None,
        owner_guid: Optional[str] = None,
        include: Optional[
            Literal["owner", "tags", "vanity_url"] | list[Literal["owner", "tags", "vanity_url"]]
        ] = None,
    ) -> Optional[ContentItem]:
        """Find first content result matching the specified conditions.

        Parameters
        ----------
        name : str, optional
            The content name specified at creation; unique within the owner's account.
        owner_guid : str, optional
            The UUID of the content owner.
        include : str or list of str, optional
            Additional details to include in the response. Allowed values: 'owner', 'tags', 'vanity_url'.

        Returns
        -------
        Optional[ContentItem]
            List of matching content items.

        Note
        ----
        Specifying both `name` and `owner_guid` returns at most one content item due to uniqueness.
        """

    @overload
    def find_one(
        self,
        *,
        name: Optional[str] = None,
        owner_guid: Optional[str] = None,
        include: Optional[Literal["owner", "tags"] | list[Literal["owner", "tags"]]] = None,
    ) -> Optional[ContentItem]:
        """Find first content result matching the specified conditions.

        **Applies to Connect versions prior to 2024.06.0.**

        Parameters
        ----------
        name : str, optional
            The content name specified at creation; unique within the owner's account.
        owner_guid : str, optional
            The UUID of the content owner.
        include : str or list of str, optional
            Additional details to include in the response. Allowed values: 'owner', 'tags'.

        Returns
        -------
        Optional[ContentItem]
            List of matching content items.

        Note
        ----
        Specifying both `name` and `owner_guid` returns at most one content item due to uniqueness.
        """

    @overload
    def find_one(self, **conditions) -> Optional[ContentItem]: ...

    def find_one(self, **conditions) -> Optional[ContentItem]:
        """Find first content result matching the specified conditions.

        Returns
        -------
        Optional[ContentItem]
        """
        items = self.find(**conditions)
        return next(iter(items), None)

    def get(self, guid: Optional[str] = None) -> ContentItem:
        """Get a content item.

        If `guid` is None, attempts to get the content item for the current context using the
        CONNECT_CONTENT_GUID environment variable, which is automatically set when running on Connect.

        Parameters
        ----------
        guid : str, optional
            The unique identifier of the content item.

        Returns
        -------
        ContentItem
        """
        if guid is None:
            guid = os.getenv("CONNECT_CONTENT_GUID")
            if not guid:
                raise RuntimeError("CONNECT_CONTENT_GUID environment variable is not set.")

        # Always request all available optional fields for the content item
        params = {"include": "owner,tags,vanity_url"}

        response = self._ctx.client.get(f"v1/content/{guid}", params=params)
        return _to_content_item(self._ctx, response.json())
