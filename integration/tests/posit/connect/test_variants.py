from pathlib import Path

import pytest
from packaging import version

from posit import connect
from posit.connect.errors import ClientError

from . import CONNECT_VERSION


@pytest.mark.skipif(
    CONNECT_VERSION <= version.parse("2023.01.1"),
    reason="Quarto not available",
)
class TestVariants:
    @classmethod
    def setup_class(cls):
        cls.client = connect.Client()
        cls.content = cls.client.content.create(name="example-quarto-minimal")

        path = Path("../../../resources/connect/bundles/example-quarto-minimal/bundle.tar.gz")
        path = Path(__file__).parent / path
        bundle = cls.content.bundles.create(str(path.resolve()))
        task = bundle.deploy()
        task.wait_for()

    @classmethod
    def teardown_class(cls):
        cls.content.destroy()
        assert cls.client.content.count() == 0

    def _variants(self):
        return self.content._variants  # pyright: ignore[reportAttributeAccessIssue]

    def test_variants(self):
        variants = self._variants()

        assert len(variants) == 1
        variant = variants[0]
        assert variant["is_default"] is True
        assert variant["name"] == "default"
        assert [v["id"] for v in variants] == [variant["id"]]

    def test_find(self):
        variant = self._variants()[0]

        found = self._variants().find(variant["id"])

        assert found["id"] == variant["id"]
        assert found["key"] == variant["key"]

    def test_find_by(self):
        variants = self._variants()

        found = variants.find_by(is_default=True)
        assert found is not None
        assert found["id"] == self._variants()[0]["id"]
        assert variants.find_by(name="no such variant") is None

    def test_render(self):
        variant = self._variants()[0]

        task = variant.render()
        task.wait_for()

        assert task.is_finished
        assert task.error_code == 0

    def test_schedules(self):
        variant = self._variants()[0]

        with pytest.warns(FutureWarning, match="experimental"):
            schedules = variant.schedules

        created = schedules.create(type="day", n=1)
        try:
            assert created["variant_id"] == variant["id"]
            assert created["app_id"] == variant["app_id"]
        finally:
            created.destroy()

    def test_send_mail(self):
        variant = self._variants()[0]
        variant.render().wait_for()
        variant = self._variants()[0]

        # The test server has no mail server, so Connect accepts the request and
        # then reports that it could not send.
        with pytest.warns(FutureWarning, match="send_mail.*experimental"):
            with pytest.raises(ClientError) as raised:
                variant.send_mail()
        assert raised.value.error_code == 89
