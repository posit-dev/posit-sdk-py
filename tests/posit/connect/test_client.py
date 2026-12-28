# pyright: reportFunctionMemberAccess=false
import gc
from unittest.mock import MagicMock, patch

import pytest
import responses
from requests.exceptions import HTTPError

from posit.connect import Client

from .api import load_mock


@pytest.fixture
def MockAuth():
    with patch("posit.connect.client.Auth") as mock:
        yield mock


@pytest.fixture
def MockConfig():
    with patch("posit.connect.client.Config") as mock:
        yield mock


@pytest.fixture
def MockSession():
    with patch("posit.connect.client.Session") as mock:
        yield mock


class TestClientInit:
    def test_no_arguments(
        self,
        MockAuth: MagicMock,
        MockConfig: MagicMock,
        MockSession: MagicMock,
    ):
        Client()
        MockConfig.assert_called_once_with(api_key=None, url=None)

    def test_one_argument(
        self,
        MockAuth: MagicMock,
        MockConfig: MagicMock,
        MockSession: MagicMock,
    ):
        url = "https://connect.example.com"
        Client(url)
        MockConfig.assert_called_once_with(api_key=None, url=url)

    def test_two_arguments(
        self,
        MockAuth: MagicMock,
        MockConfig: MagicMock,
        MockSession: MagicMock,
    ):
        url = "https://connect.example.com"
        api_key = "12345"
        Client(url, api_key)
        MockConfig.assert_called_once_with(api_key=api_key, url=url)

    def test_keyword_arguments(
        self,
        MockAuth: MagicMock,
        MockConfig: MagicMock,
        MockSession: MagicMock,
    ):
        url = "https://connect.example.com"
        api_key = "12345"
        Client(api_key=api_key, url=url)
        MockConfig.assert_called_once_with(api_key=api_key, url=url)


class TestClient:
    def test_init(
        self,
        MockAuth: MagicMock,
        MockConfig: MagicMock,
        MockSession: MagicMock,
    ):
        api_key = "12345"
        url = "https://connect.example.com"
        Client(api_key=api_key, url=url)
        MockAuth.assert_called_once_with(config=MockConfig.return_value)
        MockConfig.assert_called_once_with(api_key=api_key, url=url)
        MockSession.assert_called_once()

    @responses.activate
    @patch.dict(
        "os.environ",
        {
            "RSTUDIO_PRODUCT": "CONNECT",
            "CONNECT_CONTENT_GUID": "f2f37341-e21d-3d80-c698-a935ad614066",
        },
    )
    def test_with_user_session_token(self):
        api_key = "12345"
        url = "https://connect.example.com"
        client = Client(api_key=api_key, url=url)
        client._ctx.version = None

        responses.post(
            "https://connect.example.com/__api__/v1/oauth/integrations/credentials",
            match=[
                responses.matchers.urlencoded_params_matcher(
                    {
                        "grant_type": "urn:ietf:params:oauth:grant-type:token-exchange",
                        "subject_token_type": "urn:posit:connect:user-session-token",
                        "subject_token": "cit",
                        "requested_token_type": "urn:posit:connect:api-key",
                    },
                ),
            ],
            json={
                "access_token": "api-key",
                "issued_token_type": "urn:posit:connect:api-key",
                "token_type": "Key",
            },
        )

        responses.get(
            "https://connect.example.com/__api__/v1/content/f2f37341-e21d-3d80-c698-a935ad614066",
            json=load_mock("v1/content/f2f37341-e21d-3d80-c698-a935ad614066.json"),
        )

        responses.get(
            "https://connect.example.com/__api__/v1/content/f2f37341-e21d-3d80-c698-a935ad614066/oauth/integrations/associations",
            json=[
                {
                    "app_guid": "f2f37341-e21d-3d80-c698-a935ad614066",
                    "oauth_integration_guid": "00000000-a27b-4118-ad06-e24459b05126",
                    "oauth_integration_name": "another integration",
                    "oauth_integration_description": "another description",
                    "oauth_integration_template": "connect",
                    "created_time": "2024-10-02T18:16:09Z",
                },
            ],
        )

        visitor_client = client.with_user_session_token("cit")

        assert visitor_client.cfg.url == "https://connect.example.com/__api__"
        assert visitor_client.cfg.api_key == "api-key"

    @responses.activate
    @patch.dict(
        "os.environ",
        {
            "RSTUDIO_PRODUCT": "CONNECT",
            "CONNECT_CONTENT_GUID": "f2f37341-e21d-3d80-c698-a935ad614066",
        },
    )
    def test_with_user_session_token_bad_exchange_response_body(self):
        api_key = "12345"
        url = "https://connect.example.com"
        client = Client(api_key=api_key, url=url)
        client._ctx.version = None

        responses.post(
            "https://connect.example.com/__api__/v1/oauth/integrations/credentials",
            match=[
                responses.matchers.urlencoded_params_matcher(
                    {
                        "grant_type": "urn:ietf:params:oauth:grant-type:token-exchange",
                        "subject_token_type": "urn:posit:connect:user-session-token",
                        "subject_token": "cit",
                        "requested_token_type": "urn:posit:connect:api-key",
                    },
                ),
            ],
            json={},
        )

        responses.get(
            "https://connect.example.com/__api__/v1/content/f2f37341-e21d-3d80-c698-a935ad614066",
            json=load_mock("v1/content/f2f37341-e21d-3d80-c698-a935ad614066.json"),
        )

        responses.get(
            "https://connect.example.com/__api__/v1/content/f2f37341-e21d-3d80-c698-a935ad614066/oauth/integrations/associations",
            json=[
                {
                    "app_guid": "f2f37341-e21d-3d80-c698-a935ad614066",
                    "oauth_integration_guid": "00000000-a27b-4118-ad06-e24459b05126",
                    "oauth_integration_name": "another integration",
                    "oauth_integration_description": "another description",
                    "oauth_integration_template": "connect",
                    "created_time": "2024-10-02T18:16:09Z",
                },
            ],
        )

        with pytest.raises(ValueError) as err:
            client.with_user_session_token("cit")
        assert str(err.value) == "Unable to retrieve token."

    @patch.dict("os.environ", {"RSTUDIO_PRODUCT": "CONNECT"})
    def test_with_user_session_token_bad_token_deployed(self):
        api_key = "12345"
        url = "https://connect.example.com"
        client = Client(api_key=api_key, url=url)
        client._ctx.version = None

        with pytest.raises(ValueError) as err:
            client.with_user_session_token("")
        assert str(err.value) == "token must be set to non-empty string."

    def test_with_user_session_token_bad_token_local(self):
        api_key = "12345"
        url = "https://connect.example.com"
        client = Client(api_key=api_key, url=url)
        client._ctx.version = None

        with pytest.raises(ValueError) as e:
            client.with_user_session_token("")
        assert str(e.value) == "token must be set to non-empty string."

        with pytest.raises(ValueError) as e:
            client.with_user_session_token(None)  # type: ignore
        assert str(e.value) == "token must be set to non-empty string."

    @responses.activate
    @patch.dict(
        "os.environ",
        {
            "RSTUDIO_PRODUCT": "CONNECT",
            "CONNECT_CONTENT_GUID": "f2f37341-e21d-3d80-c698-a935ad614066",
        },
    )
    def test_with_user_session_token_audience_multiple_integrations(self):
        api_key = "12345"
        url = "https://connect.example.com"
        client = Client(api_key=api_key, url=url)
        client._ctx.version = None

        responses.post(
            "https://connect.example.com/__api__/v1/oauth/integrations/credentials",
            match=[
                responses.matchers.urlencoded_params_matcher(
                    {
                        "grant_type": "urn:ietf:params:oauth:grant-type:token-exchange",
                        "subject_token_type": "urn:posit:connect:user-session-token",
                        "subject_token": "cit",
                        "requested_token_type": "urn:posit:connect:api-key",
                        "audience": "00000000-a27b-4118-ad06-e24459b05126",
                    },
                ),
            ],
            json={
                "access_token": "api-key",
                "issued_token_type": "urn:posit:connect:api-key",
                "token_type": "Key",
            },
        )

        responses.get(
            "https://connect.example.com/__api__/v1/content/f2f37341-e21d-3d80-c698-a935ad614066",
            json=load_mock("v1/content/f2f37341-e21d-3d80-c698-a935ad614066.json"),
        )

        responses.get(
            "https://connect.example.com/__api__/v1/content/f2f37341-e21d-3d80-c698-a935ad614066/oauth/integrations/associations",
            json=[
                {
                    "app_guid": "f2f37341-e21d-3d80-c698-a935ad614066",
                    "oauth_integration_guid": "22644575-a27b-4118-ad06-e24459b05126",
                    "oauth_integration_name": "keycloak integration",
                    "oauth_integration_description": "integration description",
                    "oauth_integration_template": "custom",
                    "created_time": "2024-10-01T18:16:09Z",
                },
                {
                    "app_guid": "f2f37341-e21d-3d80-c698-a935ad614066",
                    "oauth_integration_guid": "00000000-a27b-4118-ad06-e24459b05126",
                    "oauth_integration_name": "another integration",
                    "oauth_integration_description": "another description",
                    "oauth_integration_template": "connect",
                    "created_time": "2024-10-02T18:16:09Z",
                },
            ],
        )

        visitor_client = client.with_user_session_token(
            "cit",
            audience="00000000-a27b-4118-ad06-e24459b05126",
        )

        assert visitor_client.cfg.url == "https://connect.example.com/__api__"
        assert visitor_client.cfg.api_key == "api-key"

    @responses.activate
    @patch.dict(
        "os.environ",
        {
            "RSTUDIO_PRODUCT": "CONNECT",
            "CONNECT_CONTENT_GUID": "f2f37341-e21d-3d80-c698-a935ad614066",
        },
    )
    def test_with_user_session_token_audience_does_not_exist(self):
        api_key = "12345"
        url = "https://connect.example.com"
        client = Client(api_key=api_key, url=url)
        client._ctx.version = None

        responses.post(
            "https://connect.example.com/__api__/v1/oauth/integrations/credentials",
            match=[
                responses.matchers.urlencoded_params_matcher(
                    {
                        "grant_type": "urn:ietf:params:oauth:grant-type:token-exchange",
                        "subject_token_type": "urn:posit:connect:user-session-token",
                        "subject_token": "cit",
                        "requested_token_type": "urn:posit:connect:api-key",
                        "audience": "00000001-a27b-4118-ad06-e24459b05126",
                    },
                ),
            ],
            json={
                "access_token": "api-key",
                "issued_token_type": "urn:posit:connect:api-key",
                "token_type": "Key",
            },
        )

        responses.get(
            "https://connect.example.com/__api__/v1/content/f2f37341-e21d-3d80-c698-a935ad614066",
            json=load_mock("v1/content/f2f37341-e21d-3d80-c698-a935ad614066.json"),
        )

        responses.get(
            "https://connect.example.com/__api__/v1/content/f2f37341-e21d-3d80-c698-a935ad614066/oauth/integrations/associations",
            json=[
                {
                    "app_guid": "f2f37341-e21d-3d80-c698-a935ad614066",
                    "oauth_integration_guid": "22644575-a27b-4118-ad06-e24459b05126",
                    "oauth_integration_name": "keycloak integration",
                    "oauth_integration_description": "integration description",
                    "oauth_integration_template": "custom",
                    "created_time": "2024-10-01T18:16:09Z",
                },
            ],
        )

        visitor_client = client.with_user_session_token(
            "cit", audience="00000001-a27b-4118-ad06-e24459b05126"
        )

        assert visitor_client.cfg.url == "https://connect.example.com/__api__"
        assert visitor_client.cfg.api_key == "api-key"

    @responses.activate
    @patch.dict(
        "os.environ",
        {
            "RSTUDIO_PRODUCT": "CONNECT",
            "CONNECT_CONTENT_GUID": "f2f37341-e21d-3d80-c698-a935ad614066",
        },
    )
    def test_with_user_session_token_discover_audience(self):
        api_key = "12345"
        url = "https://connect.example.com"
        client = Client(api_key=api_key, url=url)
        client._ctx.version = None

        responses.post(
            "https://connect.example.com/__api__/v1/oauth/integrations/credentials",
            match=[
                responses.matchers.urlencoded_params_matcher(
                    {
                        "grant_type": "urn:ietf:params:oauth:grant-type:token-exchange",
                        "subject_token_type": "urn:posit:connect:user-session-token",
                        "subject_token": "cit",
                        "requested_token_type": "urn:posit:connect:api-key",
                        "audience": "00000000-a27b-4118-ad06-e24459b05126",
                    },
                ),
            ],
            json={
                "access_token": "api-key",
                "issued_token_type": "urn:posit:connect:api-key",
                "token_type": "Key",
            },
        )

        responses.get(
            "https://connect.example.com/__api__/v1/content/f2f37341-e21d-3d80-c698-a935ad614066",
            json=load_mock("v1/content/f2f37341-e21d-3d80-c698-a935ad614066.json"),
        )

        responses.get(
            "https://connect.example.com/__api__/v1/content/f2f37341-e21d-3d80-c698-a935ad614066/oauth/integrations/associations",
            json=[
                {
                    "app_guid": "f2f37341-e21d-3d80-c698-a935ad614066",
                    "oauth_integration_guid": "22644575-a27b-4118-ad06-e24459b05126",
                    "oauth_integration_name": "keycloak integration",
                    "oauth_integration_description": "integration description",
                    "oauth_integration_template": "custom",
                    "created_time": "2024-10-01T18:16:09Z",
                },
                {
                    "app_guid": "f2f37341-e21d-3d80-c698-a935ad614066",
                    "oauth_integration_guid": "00000000-a27b-4118-ad06-e24459b05126",
                    "oauth_integration_name": "another integration",
                    "oauth_integration_description": "another description",
                    "oauth_integration_template": "connect",
                    "created_time": "2024-10-02T18:16:09Z",
                },
            ],
        )

        visitor_client = client.with_user_session_token("cit")

        assert visitor_client.cfg.url == "https://connect.example.com/__api__"
        assert visitor_client.cfg.api_key == "api-key"

    @responses.activate
    @patch.dict(
        "os.environ",
        {
            "RSTUDIO_PRODUCT": "CONNECT",
            "CONNECT_CONTENT_GUID": "f2f37341-e21d-3d80-c698-a935ad614066",
        },
    )
    def test_with_user_session_token_discover_audience_no_connect_integration(self):
        api_key = "12345"
        url = "https://connect.example.com"
        client = Client(api_key=api_key, url=url)
        client._ctx.version = None

        responses.post(
            "https://connect.example.com/__api__/v1/oauth/integrations/credentials",
            match=[
                responses.matchers.urlencoded_params_matcher(
                    {
                        "grant_type": "urn:ietf:params:oauth:grant-type:token-exchange",
                        "subject_token_type": "urn:posit:connect:user-session-token",
                        "subject_token": "cit",
                        "requested_token_type": "urn:posit:connect:api-key",
                    },
                ),
            ],
            status=400,
        )

        responses.get(
            "https://connect.example.com/__api__/v1/content/f2f37341-e21d-3d80-c698-a935ad614066",
            json=load_mock("v1/content/f2f37341-e21d-3d80-c698-a935ad614066.json"),
        )

        responses.get(
            "https://connect.example.com/__api__/v1/content/f2f37341-e21d-3d80-c698-a935ad614066/oauth/integrations/associations",
            json=[
                {
                    "app_guid": "f2f37341-e21d-3d80-c698-a935ad614066",
                    "oauth_integration_guid": "22644575-a27b-4118-ad06-e24459b05126",
                    "oauth_integration_name": "keycloak integration",
                    "oauth_integration_description": "integration description",
                    "oauth_integration_template": "custom",
                    "created_time": "2024-10-01T18:16:09Z",
                },
                {
                    "app_guid": "f2f37341-e21d-3d80-c698-a935ad614066",
                    "oauth_integration_guid": "00000000-a27b-4118-ad06-e24459b05126",
                    "oauth_integration_name": "another integration",
                    "oauth_integration_description": "another description",
                    "oauth_integration_template": "custom",
                    "created_time": "2024-10-02T18:16:09Z",
                },
            ],
        )

        with pytest.raises(HTTPError) as err:
            client.with_user_session_token("cit")

    def test__del__(
        self,
        MockAuth: MagicMock,
        MockConfig: MagicMock,
        MockSession: MagicMock,
    ):
        api_key = "12345"
        url = "https://connect.example.com"
        client = Client(api_key=api_key, url=url)
        del client
        # The client and its context refer to each other, so the garbage collector frees them.
        gc.collect()
        MockSession.return_value.close.assert_called_once()

    @responses.activate
    def test_chained_call_on_temporary_client(self):
        responses.get(
            "https://connect.example.com/__api__/v1/content/f2f37341-e21d-3d80-c698-a935ad614066",
            json=load_mock("v1/content/f2f37341-e21d-3d80-c698-a935ad614066.json"),
        )
        content = Client(api_key="12345", url="https://connect.example.com").content.get(
            "f2f37341-e21d-3d80-c698-a935ad614066"
        )
        assert content["guid"] == "f2f37341-e21d-3d80-c698-a935ad614066"

    def test__enter__(self):
        api_key = "12345"
        url = "https://connect.example.com"
        with Client(api_key=api_key, url=url) as client:
            assert isinstance(client, Client)

    def test__exit__(self, MockSession):
        api_key = "12345"
        url = "https://connect.example.com"
        api_key = "12345"
        url = "https://connect.example.com"
        with Client(api_key=api_key, url=url) as client:
            assert isinstance(client, Client)
        MockSession.return_value.close.assert_called_once()

    @responses.activate
    def test_connect_version(self):
        api_key = "12345"
        url = "https://connect.example.com"
        client = Client(api_key=api_key, url=url)

        # The actual server_settings response has a lot more attributes, but we
        # don't need to include them all here because we don't use them
        responses.get(
            "https://connect.example.com/__api__/server_settings",
            json={"version": "2024.01.0"},
        )
        assert client.version == "2024.01.0"

    @responses.activate
    def test_me_request(self):
        responses.get(
            "https://connect.example.com/__api__/v1/user",
            json=load_mock("v1/user.json"),
        )

        con = Client(api_key="12345", url="https://connect.example.com/")
        assert con.me["username"] == "carlos12"

    def test_request(self, MockSession):
        api_key = "12345"
        url = "https://connect.example.com"
        client = Client(api_key=api_key, url=url)
        client.request("GET", "/foo")
        MockSession.return_value.request.assert_called_once_with(
            "GET",
            "https://connect.example.com/__api__/foo",
        )

    def test_get(self, MockSession):
        api_key = "12345"
        url = "https://connect.example.com"
        client = Client(api_key=api_key, url=url)
        client.get("/foo")
        MockSession.return_value.get.assert_called_once_with(
            "https://connect.example.com/__api__/foo"
        )

    def test_post(self, MockSession):
        api_key = "12345"
        url = "https://connect.example.com"
        client = Client(api_key=api_key, url=url)
        client.post("/foo")
        MockSession.return_value.post.assert_called_once_with(
            "https://connect.example.com/__api__/foo"
        )

    def test_put(self, MockSession):
        api_key = "12345"
        url = "https://connect.example.com"
        client = Client(api_key=api_key, url=url)
        client.put("/foo")
        MockSession.return_value.put.assert_called_once_with(
            "https://connect.example.com/__api__/foo"
        )

    def test_patch(self, MockSession):
        api_key = "12345"
        url = "https://connect.example.com"
        client = Client(api_key=api_key, url=url)
        client.patch("/foo")
        MockSession.return_value.patch.assert_called_once_with(
            "https://connect.example.com/__api__/foo"
        )

    def test_delete(self, MockSession):
        api_key = "12345"
        url = "https://connect.example.com"
        client = Client(api_key=api_key, url=url)
        client.delete("/foo")
        MockSession.return_value.delete.assert_called_once_with(
            "https://connect.example.com/__api__/foo"
        )


class TestClientOAuth:
    def test_required_version(self):
        api_key = "12345"
        url = "https://connect.example.com"
        client = Client(api_key=api_key, url=url)
        client._ctx.version = "2024.07.0"

        with pytest.raises(RuntimeError):
            client.oauth  # noqa: B018
