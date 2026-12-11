import pytest
from packaging import version

from posit import connect
from posit.connect.errors import ClientError

from .. import CONNECT_VERSION


@pytest.mark.skipif(
    CONNECT_VERSION <= version.parse("2024.06.0"),
    reason="OAuth Integrations not supported.",
)
class TestSessions:
    """A fresh server has no OAuth sessions, and one cannot be created without a browser login.

    Destroying a session is therefore covered by unit tests only.
    """

    @classmethod
    def setup_class(cls):
        cls.client = connect.Client()

    def test_sequence(self):
        assert len(self.client.oauth.sessions) == 0

    def test_fetch_all(self):
        assert len(list(self.client.oauth.sessions.fetch(all=True))) == 0

    def test_find_unknown(self):
        with pytest.raises(ClientError):
            self.client.oauth.sessions.find("00000000-0000-0000-0000-000000000000")

    def test_find_by(self):
        assert self.client.oauth.sessions.find_by(user_guid="nobody") is None
