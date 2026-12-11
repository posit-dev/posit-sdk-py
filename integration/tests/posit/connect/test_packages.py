from pathlib import Path

import pytest
from packaging import version

from posit import connect

from . import CONNECT_VERSION


@pytest.mark.skipif(
    CONNECT_VERSION < version.parse("2024.10.0-dev"),
    reason="Packages API unavailable",
)
class TestPackages:
    @classmethod
    def setup_class(cls):
        cls.client = connect.Client()
        cls.content = cls.client.content.create(name=cls.__name__)
        path = Path("../../../resources/connect/bundles/example-flask-minimal/bundle.tar.gz")
        path = (Path(__file__).parent / path).resolve()
        bundle = cls.content.bundles.create(str(path))
        task = bundle.deploy()
        task.wait_for()

    @classmethod
    def teardown_class(cls):
        cls.content.destroy()

    def test(self):
        assert list(self.client.packages)
        assert list(self.content.packages)

    def test_reading_part_then_all_of_a_sequence_agrees(self):
        packages = self.client.packages
        first = packages[0]
        assert first == list(packages)[0]
        assert len(packages) == len(list(packages))

    def test_find_by(self):
        package = self.client.packages.find_by(name="flask")
        assert package
        assert package["name"] == "flask"

        package = self.content.packages.find_by(name="flask")
        assert package
        assert package["name"] == "flask"
