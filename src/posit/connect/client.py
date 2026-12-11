"""Client connection for Posit Connect."""

from __future__ import annotations

from typing_extensions import TYPE_CHECKING, Optional, overload

from . import hooks, me
from .auth import Auth
from .config import Config
from .content import Content, _Content
from .context import Context, ContextManager, requires
from .environments import _Environments
from .groups import Groups, _Groups
from .metrics.metrics import Metrics
from .oauth.oauth import OAuth
from .oauth.types import OAuthIntegrationType, OAuthTokenType
from .resources import _PaginatedResourceSequence
from .sessions import Session
from .system import System, _System
from .tags import Tags, _Tags
from .tasks import Tasks, _Tasks
from .users import User, Users, _Users
from .vanities import Vanities, _Vanities

if TYPE_CHECKING:
    from requests import Response

    from .environments import Environments
    from .packages import Packages


class Client(ContextManager):
    """
    Client connection for Posit Connect.

    This class provides an interface to interact with the Posit Connect API,
    allowing for authentication, resource management, and data retrieval.

    Parameters
    ----------
    api_key : str, optional
        API key for authentication
    url : str, optional
        Sever API URL

    Attributes
    ----------
    content: Content
        Content resource.
    environments: Environments
        Environments resource.
    groups: Groups
        Groups resource.
    me: User
        Current user resource.
    metrics: Metrics
        Metrics resource.
    oauth: OAuth
        OAuth resource.
    packages: Packages
        Packages resource.
    system: System
        System resource.
    tags: Tags
        Tags resource.
    tasks: Tasks
        Tasks resource.
    users: Users
        Users resource.
    vanities: Vanities
        Vanities resource.
    version: str
        The server version.
    """

    @overload
    def __init__(self) -> None:
        """Initialize a Client instance.

        Creates a client instance using credentials read from the environment.

        Environment Variables
        ---------------------
        CONNECT_SERVER - The Connect server URL.
        CONNECT_API_KEY - The API key credential for client authentication.

        Examples
        --------
        Client()
        """

    @overload
    def __init__(self, url: str) -> None:
        """Initialize a Client instance.

        Creates a client instance using a provided URL and API key credential read from the environment.

        Environment Variables
        ---------------------
        CONNECT_API_KEY - The API key credential for client authentication.

        Parameters
        ----------
        url : str
            The Connect server URL.

        Examples
        --------
        Client("https://connect.example.com")
        """

    @overload
    def __init__(self, url: str, api_key: str) -> None:
        """Initialize a Client instance.

        Parameters
        ----------
        url : str
            The Connect server URL.
        api_key : str
            The API key credential for client authentication.

        Examples
        --------
        >>> Client("https://connect.example.com", os.getenv("CONNECT_API_KEY"))
        """

    def __init__(self, *args, **kwargs) -> None:
        """Initialize a Client instance.

        Environment Variables
        ---------------------
        CONNECT_SERVER - The Connect server URL.
        CONNECT_API_KEY - The API key credential for client authentication.

        Parameters
        ----------
        *args
            Variable length argument list. Can accept:
            - (url: str)
                url: str
                    The Connect server URL.
            - (url: str, api_key: str)
                url: str
                    The Connect server URL.
                api_key: str
                    The API key credential for client authentication.

        **kwargs
            Keyword arguments. Can include 'url' and 'api_key'.

        Examples
        --------
        >>> Client()
        >>> Client("https://connect.example.com")
        >>> Client("https://connect.example.com", os.getenv("CONNECT_API_KEY"))
        >>> Client(api_key=os.getenv("CONNECT_API_KEY"), url="https://connect.example.com")
        """
        api_key = None
        url = None
        if len(args) == 1 and isinstance(args[0], str):
            url = args[0]
        elif len(args) == 2 and isinstance(args[0], str) and isinstance(args[1], str):
            url = args[0]
            api_key = args[1]
        else:
            if "api_key" in kwargs and isinstance(kwargs["api_key"], str):
                api_key = kwargs["api_key"]
            if "url" in kwargs and isinstance(kwargs["url"], str):
                url = kwargs["url"]

        self.cfg = Config(api_key=api_key, url=url)
        session = Session()
        session.auth = Auth(config=self.cfg)
        session.hooks["response"].append(hooks.check_for_deprecation_header)
        session.hooks["response"].append(hooks.handle_errors)
        self.session = session
        self._ctx = Context(self)

    @requires("2025.01.0")
    def with_user_session_token(
        self,
        token: str,
        audience: Optional[str] = None,
    ) -> Client:
        """Create a new Client scoped to the user specified in the user session token.

        Create a new Client instance from a user session token exchange for an api key scoped to the
        user specified in the token (the user viewing your app). If running your application locally,
        a user session token will not exist, which will cause this method to result in an error needing
        to be handled in your application.

        Depending on the type of application you are building, the user session token is retrieved in
        a variety of ways. For example, in Streamlit and Shiny applications, the token is stored in the
        context or session object headers using the `Posit-Connect-User-Session-Token` key. For API
        applications, the token is added to the request headers.

        Parameters
        ----------
        token : str
            The user session token.
        audience : str, optional
            The audience for the token exchange. This is the integration GUID of the Connect API integration
            that is associate with the content. If not provided when there are multiple integrations, the
            function will attempt to determine the audience from the current content associations.

        Returns
        -------
        Client
            A new Client instance authenticated with an API key exchanged for the user session token.

        Raises
        ------
        ValueError
            If the provided token is `None` or empty or if the exchange response is malformed.
        ClientError
            If the token exchange request with the Connect Server fails.

        Examples
        --------
        ```python
        from posit.connect import Client

        client = Client().with_user_session_token("my-user-session-token")
        ```

        Example using user session token from Shiny session:
        ```python
        from posit.connect import Client
        from shiny.express import render, session

        client = Client()


        @reactive.calc
        def visitor_client():
            ## read the user session token and generate a new client
            user_session_token = session.http_conn.headers.get("Posit-Connect-User-Session-Token")
            return client.with_user_session_token(user_session_token)


        @render.text
        def user_profile():
            # fetch the viewer's profile information
            return visitor_client().me
        ```

        Example of when the visitor's token could not be retrieved (for
        example, if this app allows unauthenticated access) and handle
        that in cases where a token is expected.
        ```python
        from posit.connect import Client
        import requests

        # Simulate request without header
        mock_request = requests.Request()
        visitor_client = None
        token = request.headers.get("Posit-Connect-User-Session-Token")
        if token:
            visitor_client = Client().with_user_session_token(token)
        else:
            print("This app requires a user session token to operate.")
        ```
        """
        if token is None or token == "":
            raise ValueError("token must be set to non-empty string.")

        # If the audience is not provided and there are multiple associations,
        # we will try to find the Connect API integration GUID from the content resource.
        current_content_associations = list(self.content.find().oauth.associations)
        if audience is None and len(current_content_associations) > 1:
            connect_api_integration_guids = [
                a["oauth_integration_guid"]
                for a in current_content_associations
                if a.get("oauth_integration_template") == OAuthIntegrationType.CONNECT
            ]
            if len(connect_api_integration_guids) == 1:
                audience = connect_api_integration_guids[0]

        visitor_credentials = self.oauth.get_credentials(
            token,
            requested_token_type=OAuthTokenType.API_KEY,
            audience=audience,
        )

        visitor_api_key = visitor_credentials.get("access_token", "")
        if visitor_api_key == "":
            raise ValueError("Unable to retrieve token.")

        return Client(url=self.cfg.url, api_key=visitor_api_key)

    @property
    def content(self) -> Content:
        """
        The content resource interface.

        Returns
        -------
        Content
            The content resource instance.
        """
        return _Content(self._ctx, "v1/content")

    @property
    @requires(version="2023.05.0")
    def environments(self) -> Environments:
        return _Environments(self._ctx, "v1/environments")

    @property
    def groups(self) -> Groups:
        """The groups resource interface.

        Returns
        -------
        Groups
            The groups resource interface.
        """
        return _Groups(self._ctx, "v1/groups")

    @property
    def me(self) -> User:
        """
        The connected user.

        Returns
        -------
        User
            The currently authenticated user.
        """
        return me.get(self._ctx)

    @property
    def metrics(self) -> Metrics:
        """
        The Metrics API interface.

        The Metrics API is designed for capturing, retrieving, and managing
        quantitative measurements of Connect interactions. It is commonly used
        for monitoring and analyzing system performance, user behavior, and
        business processes. This API facilitates real-time data collection and
        accessibility, enabling organizations to make informed decisions based
        on key performance indicators (KPIs).

        Returns
        -------
        Metrics
            The metrics API instance.

        Examples
        --------
        >>> from posit import connect
        >>> client = connect.Client()
        >>> content_guid = "2243770d-ace0-4782-87f9-fe2aeca14fc8"
        >>> events = client.metrics.usage.fetch(content_guid=content_guid)
        >>> len(list(events))
        24
        """
        return Metrics(self._ctx)

    @property
    @requires(version="2024.08.0")
    def oauth(self) -> OAuth:
        """
        The OAuth API interface.

        Returns
        -------
        OAuth
            The oauth API instance.
        """
        return OAuth(self._ctx, self.cfg.api_key)

    @property
    @requires(version="2024.11.0")
    def packages(self) -> Packages:
        return _PaginatedResourceSequence(
            self._ctx, "v1/packages", uid="name", page_size=1_000_000
        )

    @property
    def system(self) -> System:
        return _System(self._ctx, "v1/system")

    @property
    def tags(self) -> Tags:
        """
        The tags resource interface.

        Returns
        -------
        Tags
            The tags resource instance.

        Examples
        --------
        ```python
        import posit

        client = posit.connect.Client()

        tags = list(client.tags)
        ```
        """
        return _Tags(self._ctx, "v1/tags", uid="id")

    @property
    def tasks(self) -> Tasks:
        """
        The tasks resource interface.

        Returns
        -------
        tasks.Tasks
            The tasks resource instance.
        """
        return _Tasks(self._ctx, "v1/tasks")

    @property
    def users(self) -> Users:
        """
        The users resource interface.

        Returns
        -------
        Users
            The users resource instance.
        """
        return _Users(self._ctx, "v1/users")

    @property
    def vanities(self) -> Vanities:
        """
        The vanities resource interface.

        Returns
        -------
        vanities.Vanities
            The vanities on the server.
        """
        return _Vanities(self._ctx, "v1/vanities", uid="content_guid")

    @property
    def version(self) -> str | None:
        """
        The server version.

        Returns
        -------
        str
            The version of the Posit Connect server.
        """
        return self._ctx.version

    def __del__(self):
        """Close the session when the Client instance is deleted."""
        if hasattr(self, "session") and self.session is not None:
            self.session.close()

    def __enter__(self):
        """Enter method for using the client as a context manager."""
        return self

    def __exit__(self, exc_type, exc_value, exc_tb):
        """
        Close the session if it exists.

        Parameters
        ----------
        exc_type : type
            The type of the exception raised (if any).
        exc_value : Exception
            The exception instance raised (if any).
        exc_tb : traceback
            The traceback for the exception raised (if any).
        """
        if hasattr(self, "session") and self.session is not None:
            self.session.close()

    def request(self, method: str, path: str, **kwargs) -> Response:
        """
        Send an HTTP request.

        A facade for [](`requests.request`) configured for the target server.

        Parameters
        ----------
        method : str
            The HTTP method to use for the request.
        path : str
            Appended to the url object attribute.
        **kwargs
            Additional keyword arguments passed to [](`requests.request`).

        Returns
        -------
        Response
            A [](`requests.Response`) object.
        """
        url = self.cfg.url + path
        return self.session.request(method, url, **kwargs)

    def get(self, path: str, **kwargs) -> Response:
        """
        Send a GET request.

        A facade for [](`requests.get`) configured for the target server.

        Parameters
        ----------
        path : str
            Appended to the configured base url.
        **kwargs
            Additional keyword arguments passed to [](`requests.get`).

        Returns
        -------
        Response
            A [](`requests.Response`) object.
        """
        url = self.cfg.url + path
        return self.session.get(url, **kwargs)

    def post(self, path: str, **kwargs) -> Response:
        """
        Send a POST request.

        A facade for [](`requests.post`) configured for the target server.

        Parameters
        ----------
        path : str
            Appended to the configured base url.
        **kwargs
            Additional keyword arguments passed to [](`requests.post`).

        Returns
        -------
        Response
            A [](`requests.Response`) object.
        """
        url = self.cfg.url + path
        return self.session.post(url, **kwargs)

    def put(self, path: str, **kwargs) -> Response:
        """
        Send a PUT request.

        A facade for [](`requests.put`) configured for the target server.

        Parameters
        ----------
        path : str
            Appended to the configured base url.
        **kwargs
            Additional keyword arguments passed to [](`requests.put`).

        Returns
        -------
        Response
            A [](`requests.Response`) object.
        """
        url = self.cfg.url + path
        return self.session.put(url, **kwargs)

    def patch(self, path: str, **kwargs) -> Response:
        """
        Send a PATCH request.

        A facade for [](`requests.patch`) configured for the target server.

        Parameters
        ----------
        path : str
            Appended to the configured base url.
        **kwargs
            Additional keyword arguments passed to [](`requests.patch`).

        Returns
        -------
        Response
            A [](`requests.Response`) object.
        """
        url = self.cfg.url + path
        return self.session.patch(url, **kwargs)

    def delete(self, path: str, **kwargs) -> Response:
        """
        Send a DELETE request.

        A facade for [](`requests.delete`) configured for the target server.

        Parameters
        ----------
        path : str
            Appended to the configured base url.
        **kwargs
            Additional keyword arguments passed to [](`requests.delete`).

        Returns
        -------
        Response
            A [](`requests.Response`) object.
        """
        url = self.cfg.url + path
        return self.session.delete(url, **kwargs)
