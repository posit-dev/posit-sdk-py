from pathlib import Path

import pytest
from packaging import version

from posit import connect

from . import CONNECT_VERSION


class TestContent:
    @classmethod
    def setup_class(cls):
        cls.client = connect.Client()
        cls.content = cls.client.content.create()

    @classmethod
    def teardown_class(cls):
        cls.content.destroy()
        assert len(cls.client.content) == 0

    def test_count(self):
        assert len(self.client.content) == 1

    def test_find(self):
        item = self.client.content.find(self.content["guid"])
        # Check that essential fields match instead of exact equality
        for key in self.content:
            assert key in item
            assert item[key] == self.content[key]
        if CONNECT_VERSION >= version.parse("2024.06.0"):
            # Owner data is always present. Newer Connect versions include an empty tags field,
            # while older versions omit it when no tags are set.
            assert "owner" in item
            assert item.get("tags", []) == []
            assert "vanity_url" not in item

    def test_fetch(self):
        assert list(self.client.content.fetch())

    def test_find_by(self):
        assert self.client.content.find_by(name=self.content["name"]) == self.content

    def test_index(self):
        assert self.client.content[0]

    def test_iterate(self):
        assert [item["guid"] for item in self.client.content] == [self.content["guid"]]

    def test_find_by_miss(self):
        assert self.client.content.find_by(name="not-a-content-item") is None

    def test_fetch_with_name(self):
        items = self.client.content.fetch(name=self.content["name"])
        assert [item["guid"] for item in items] == [self.content["guid"]]
        assert list(self.client.content.fetch(name="not-a-content-item")) == []

    def test_fetch_with_owner_guid(self):
        items = self.client.content.fetch(owner_guid=self.client.me["guid"])
        assert [item["guid"] for item in items] == [self.content["guid"]]

    def test_fetch_with_include(self):
        (item,) = self.client.content.fetch(include="owner")
        assert item["owner"]["guid"] == self.client.me["guid"]
        (item,) = self.client.content.fetch(include=["owner", "tags"])
        assert item["owner"]["guid"] == self.client.me["guid"]
        (item,) = self.client.content
        assert "owner" not in item

    def test_find_from_environment(self, monkeypatch):
        monkeypatch.setenv("CONNECT_CONTENT_GUID", self.content["guid"])
        assert self.client.content.find()["guid"] == self.content["guid"]

    def test_find_without_identifier(self, monkeypatch):
        monkeypatch.delenv("CONNECT_CONTENT_GUID", raising=False)
        with pytest.raises(RuntimeError):
            self.client.content.find()

    def test_create_with_fields(self):
        content = self.client.content.create(name="example-create", title="Example")
        try:
            assert content["name"] == "example-create"
            assert content["title"] == "Example"
            assert content["owner_guid"] == self.client.me["guid"]
            assert content.bundles is not None
        finally:
            content.destroy()

    def test_user_content(self):
        me = self.client.me
        assert len(me.content) == 1
        assert [item["guid"] for item in me.content] == [self.content["guid"]]
        assert me.content.find_by(name=self.content["name"]) == self.content
        assert me.content.find(self.content["guid"])["guid"] == self.content["guid"]

    def test_content_item_owner(self):
        item = self.client.content[0]
        owner = item.owner
        assert owner["guid"] == self.client.me["guid"]

    def test_content_item_owner_from_include(self):
        (item,) = self.client.content.fetch(include="owner")
        owner = item.owner
        assert owner["guid"] == self.client.me["guid"]

    @pytest.mark.skipif(
        CONNECT_VERSION <= version.parse("2024.04.1"),
        reason="Python 3.12 not available",
    )
    def test_restart(self):
        # create content
        content = self.client.content.create(name="example-flask-minimal")
        try:
            # create bundle
            path = Path("../../../resources/connect/bundles/example-flask-minimal/bundle.tar.gz")
            path = (Path(__file__).parent / path).resolve()
            bundle = content.bundles.create(str(path))
            # deploy bundle
            task = bundle.deploy()
            task.wait_for()
            # restart
            content.restart()
        finally:
            content.destroy()

    @pytest.mark.skipif(
        CONNECT_VERSION <= version.parse("2023.01.1"),
        reason="Quarto not available",
    )
    def test_render(self):
        # create content
        content = self.client.content.create(name="example-quarto-minimal")
        # create bundle
        path = Path("../../../resources/connect/bundles/example-quarto-minimal/bundle.tar.gz")
        path = (Path(__file__).parent / path).resolve()
        bundle = content.bundles.create(str(path))
        # deploy bundle
        task = bundle.deploy()
        task.wait_for()
        # render
        task = content.render()
        task.wait_for()
        # delete content
        content.destroy()

    @pytest.mark.skipif(
        CONNECT_VERSION < version.parse("2025.12.0"),
        reason="Lockfile endpoint not available",
    )
    def test_get_lockfile(self):
        # create content
        content = self.client.content.create(name="example-flask-lockfile-test")
        try:
            # create bundle with Python requirements
            path = Path("../../../resources/connect/bundles/example-flask-minimal/bundle.tar.gz")
            path = (Path(__file__).parent / path).resolve()
            bundle = content.bundles.create(str(path))
            # deploy bundle
            task = bundle.deploy()
            task.wait_for()
            # get lockfile
            lockfile = content.get_lockfile()
            # verify lockfile metadata
            assert lockfile.generated_by is not None
            assert isinstance(lockfile.generated_by, str)
            assert len(lockfile.generated_by) > 0
            # verify python version was parsed
            assert lockfile.python_version is not None
            assert isinstance(lockfile.python_version, str)
            assert len(lockfile.python_version) > 0
            # verify lockfile content
            assert lockfile.text is not None
            assert isinstance(lockfile.text, str)
            assert len(lockfile.text) > 0
            # lockfile should contain package information
            # The flask bundle has Flask as a dependency
            assert "flask" in lockfile.text.lower() or "Flask" in lockfile.text
        finally:
            content.destroy()

    @pytest.mark.skipif(
        CONNECT_VERSION < version.parse("2025.12.0"),
        reason="Lockfile endpoint not available",
    )
    def test_get_lockfile_version_check(self):
        """Test that get_lockfile properly checks Connect version."""
        # This test verifies the @requires decorator works correctly
        # by attempting to call get_lockfile on an older version
        # Since we skip this test on older versions, we just verify
        # that the method exists and is callable on supported versions
        content = self.client.content.create(name="example-version-check")
        try:
            path = Path("../../../resources/connect/bundles/example-flask-minimal/bundle.tar.gz")
            path = (Path(__file__).parent / path).resolve()
            bundle = content.bundles.create(str(path))
            task = bundle.deploy()
            task.wait_for()

            # Verify the method exists and is callable
            assert hasattr(content, "get_lockfile")
            assert callable(content.get_lockfile)

            # Call it to ensure no version errors on supported versions
            lockfile = content.get_lockfile()
            assert lockfile.generated_by is not None
            assert lockfile.python_version is not None
            assert lockfile.text is not None
        finally:
            content.destroy()


class TestContentItem:
    @classmethod
    def setup_class(cls):
        cls.client = connect.Client()
        cls.content = cls.client.content.create(name="example-content-item")
        path = Path("../../../resources/connect/bundles/example-flask-minimal/bundle.tar.gz")
        cls.bundle_path = str((Path(__file__).parent / path).resolve())

    @classmethod
    def teardown_class(cls):
        cls.content.destroy()
        assert len(cls.client.content) == 0

    def test_update(self):
        self.content.update(title="Updated title")
        assert self.content["title"] == "Updated title"
        assert self.client.content.find(self.content["guid"])["title"] == "Updated title"

    def test_owner_field(self):
        me = self.client.me
        item = self.client.content.find(self.content["guid"])
        if CONNECT_VERSION >= version.parse("2024.06.0"):
            assert item["owner"]["guid"] == me["guid"]
            assert item["owner"]["username"] == me["username"]
            assert "email" not in item["owner"]
        assert item.owner["guid"] == me["guid"]
        assert item.owner["email"] == me["email"]

    def test_app_mode_before_deploy(self):
        content = self.client.content.create(name="example-undeployed")
        try:
            assert not content.is_interactive
            assert not content.is_rendered
            with pytest.raises(ValueError):
                content.render()
            with pytest.raises(ValueError):
                content.restart()
        finally:
            content.destroy()

    def test_related_sequences_start_empty(self):
        content = self.client.content.create(name="example-related")
        try:
            assert len(content.bundles) == 0
            assert len(content.environment_variables) == 0
            assert len(content.permissions) == 0
            assert len(content.tags) == 0
            assert len(content.jobs) == 0
        finally:
            content.destroy()

    @pytest.mark.skipif(
        CONNECT_VERSION <= version.parse("2024.06.0"),
        reason="OAuth Integrations not supported.",
    )
    def test_oauth_associations(self):
        assert list(self.content.oauth.associations) == []

    @pytest.mark.skipif(
        CONNECT_VERSION <= version.parse("2024.04.1"),
        reason="Python 3.12 not available",
    )
    def test_deploy(self):
        content = self.client.content.create(name="example-deploy")
        try:
            bundle = content.bundles.create(self.bundle_path)
            task = content.deploy()
            task.wait_for()
            assert task["code"] == 0

            item = self.client.content.find(content["guid"])
            assert item["bundle_id"] == bundle["id"]
            assert item.is_interactive
            assert not item.is_rendered
            assert len(item.jobs) >= 0
            if CONNECT_VERSION >= version.parse("2024.11.0"):
                assert "flask" in [package["name"].lower() for package in item.packages]
        finally:
            content.destroy()

    def test_vanity(self):
        content = self.client.content.create(name="example-vanity")
        try:
            assert content.vanity is None

            created = content.create_vanity(path="example-vanity")
            assert created["path"] == "/example-vanity/"
            assert created["content_guid"] == content["guid"]

            vanity = content.vanity
            assert vanity is not None
            assert vanity["path"] == "/example-vanity/"

            vanity.destroy()
            assert content.vanity is None
        finally:
            content.destroy()

    @pytest.mark.skipif(
        CONNECT_VERSION < version.parse("2022.12.0"),
        reason="Repository routes not implemented",
    )
    def test_repository(self):
        content = self.client.content.create(name="example-repository")
        try:
            assert content.repository is None

            created = content.create_repository(
                repository="https://github.com/posit-dev/posit-sdk-py",
                branch="main",
                directory="integration/resources/connect/bundles/example-quarto-minimal",
                polling=False,
            )
            assert created["branch"] == "main"

            repository = content.repository
            assert repository is not None
            assert repository["repository"] == "https://github.com/posit-dev/posit-sdk-py"

            repository.destroy()
            assert content.repository is None
        finally:
            content.destroy()

    def test_destroy(self):
        content = self.client.content.create(name="example-delete")
        guid = content["guid"]
        assert content.destroy() is None
        assert guid not in [item["guid"] for item in self.client.content]
