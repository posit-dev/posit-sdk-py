from pathlib import Path

import pytest
from packaging import version

from posit.connect import Client

from . import CONNECT_VERSION

requires_runtime_caches = pytest.mark.skipif(
    CONNECT_VERSION < version.parse("2024.05.0"),
    reason="Cache runtimes not implemented",
)


class _DeployedContent:
    """Deploys content so that Connect has a runtime cache."""

    @classmethod
    def setup_class(cls):
        cls.client = Client()
        cls.content = cls.client.content.create(name=cls.__name__)
        path = Path("../../../resources/connect/bundles/example-flask-minimal/bundle.tar.gz")
        path = (Path(__file__).parent / path).resolve()
        bundle = cls.content.bundles.create(str(path))
        task = bundle.deploy()
        task.wait_for()

    @classmethod
    def teardown_class(cls):
        cls.content.destroy()


@requires_runtime_caches
class TestSystem(_DeployedContent):
    def test_runtime_caches(self):
        runtimes = self.client.system.caches.runtime
        assert len(runtimes) > 0

    def test_runtime_caches_fetch(self):
        runtimes = self.client.system.caches.runtime
        assert list(self.client.system.caches.runtime.fetch()) == list(runtimes)

    def test_runtime_caches_find_by(self):
        cache = self.client.system.caches.runtime[0]
        assert self.client.system.caches.runtime.find_by(**cache) == cache
        assert self.client.system.caches.runtime.find_by(language="no-such-language") is None

    def test_runtime_cache_destroy(self):
        # Find existing runtime caches
        runtimes = self.client.system.caches.runtime
        assert len(runtimes) > 0

        # Get the first cache for testing
        cache = runtimes[0]

        # Test dry run destroy (should return None and not actually destroy)
        result = cache.destroy(dry_run=True)
        assert result is None

        # Verify cache still exists after dry run
        runtimes_after_dry_run = self.client.system.caches.runtime
        assert len(runtimes_after_dry_run) == len(runtimes)

        # Test actual destroy
        task = cache.destroy()
        assert task is not None
        task.wait_for()

        # Verify cache was removed
        runtimes_after_destroy = self.client.system.caches.runtime
        assert len(runtimes_after_destroy) == len(runtimes) - 1


# Destroying the only runtime cache leaves none behind, and redeploying does not
# rebuild it, so destroying through the sequence needs its own Connect container.
@requires_runtime_caches
class TestSystemRuntimeCachesDestroy(_DeployedContent):
    def test_runtime_caches_destroy(self):
        runtimes = self.client.system.caches.runtime
        assert len(runtimes) > 0
        cache = runtimes[0]

        result = self.client.system.caches.runtime.destroy(
            language=cache["language"],
            version=cache["version"],
            image_name=cache["image_name"],
            dry_run=True,
        )
        assert result is None
        assert len(self.client.system.caches.runtime) == len(runtimes)

        task = self.client.system.caches.runtime.destroy(
            language=cache["language"],
            version=cache["version"],
            image_name=cache["image_name"],
        )
        assert task is not None
        task.wait_for()
        assert len(self.client.system.caches.runtime) == len(runtimes) - 1
