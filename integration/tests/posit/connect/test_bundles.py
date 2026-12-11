import io
import tempfile
import time
from pathlib import Path

import pytest
from packaging import version

from posit import connect

from . import CONNECT_VERSION


class TestBundles:
    @classmethod
    def setup_class(cls):
        cls.client = connect.Client()
        cls.content = cls.client.content.create(
            name=f"test-bundles-{int(time.time())}",
            title="Test Bundles",
            access_type="all",
        )
        # Path to the test bundle
        bundle_path = Path(
            "../../../resources/connect/bundles/example-flask-minimal/bundle.tar.gz"
        )
        cls.bundle_path = (Path(__file__).parent / bundle_path).resolve()

    @classmethod
    def teardown_class(cls):
        cls.content.destroy()

    def test_create_bundle(self):
        """Test creating a bundle."""
        bundle = self.content.bundles.create(str(self.bundle_path))
        assert bundle["id"]
        assert bundle["content_guid"] == self.content["guid"]

    def test_fetch_bundles(self):
        """Test fetching all bundles."""
        created_bundle = self.content.bundles.create(str(self.bundle_path))

        bundles = self.content.bundles
        assert len(bundles) >= 1
        assert created_bundle["id"] in [bundle["id"] for bundle in bundles]
        assert created_bundle["id"] in [bundle["id"] for bundle in bundles.fetch()]

    def test_find_bundle_by(self):
        """Test finding the first bundle matching conditions."""
        created_bundle = self.content.bundles.create(str(self.bundle_path))

        bundle = self.content.bundles.find_by(id=created_bundle["id"])
        assert bundle is not None
        assert bundle["content_guid"] == self.content["guid"]
        assert self.content.bundles.find_by(id="not-a-bundle") is None

    def test_find_bundle(self):
        """Test finding a specific bundle."""
        # Create a bundle first
        created_bundle = self.content.bundles.create(str(self.bundle_path))

        bundle = self.content.bundles.find(created_bundle["id"])
        assert bundle["id"] == created_bundle["id"]

    @pytest.mark.skipif(
        CONNECT_VERSION < version.parse("2025.02.0"), reason="Requires Connect 2025.02.0 or later"
    )
    def test_active_bundle(self):
        """Test retrieving the active bundle."""
        # Initially, no bundle should be active
        assert self.content.bundles.active() is None

        # Create and deploy a bundle
        bundle = self.content.bundles.create(str(self.bundle_path))
        task = bundle.deploy()
        task.wait_for()

        # Wait for the bundle to become active
        max_retries = 10
        active_bundle = None
        for _ in range(max_retries):
            active_bundle = self.content.bundles.active()
            if active_bundle is not None:
                break
            time.sleep(1)

        # Verify the bundle is now active
        assert active_bundle is not None
        assert active_bundle["id"] == bundle["id"]
        assert active_bundle.get("active") is True

        # Create another bundle but don't deploy it
        bundle2 = self.content.bundles.create(str(self.bundle_path))

        # Verify the active bundle is still the first one
        active_bundle = self.content.bundles.active()
        assert active_bundle is not None
        assert active_bundle["id"] == bundle["id"]
        assert active_bundle["id"] != bundle2["id"]

    def test_download_bundle(self):
        """Test downloading a bundle to memory and to a file."""
        bundle = self.content.bundles.create(str(self.bundle_path))
        expected = self.bundle_path.read_bytes()

        buffer = io.BytesIO()
        bundle.download(buffer)
        assert buffer.getvalue() == expected

        with tempfile.TemporaryDirectory() as directory:
            output = str(Path(directory) / "bundle.tar.gz")
            bundle.download(output)
            assert Path(output).read_bytes() == expected

    def test_bundle_metadata(self):
        """Test that bundle metadata is readable as a mapping."""
        bundle = self.content.bundles.create(str(self.bundle_path))
        assert "metadata" in bundle
        assert dict(bundle["metadata"]) == bundle["metadata"]

    def test_destroy_bundle(self):
        """Test destroying a bundle."""
        bundle = self.content.bundles.create(str(self.bundle_path))
        before = [b["id"] for b in self.content.bundles]
        assert bundle["id"] in before

        bundle.destroy()

        after = [b["id"] for b in self.content.bundles]
        assert bundle["id"] not in after
