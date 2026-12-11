from posit import connect


class TestVanities:
    @classmethod
    def setup_class(cls):
        cls.client = connect.Client()

    @classmethod
    def teardown_class(cls):
        assert cls.client.content.count() == 0

    def test_all(self):
        content = self.client.content.create(name="example")

        # None by default
        vanities = self.client.vanities
        assert len(vanities) == 0

        # Set
        content.vanity = "example"

        # Get
        vanities = self.client.vanities
        assert len(vanities) == 1

        # Cleanup
        content.delete()

        vanities = self.client.vanities
        assert len(vanities) == 0

    def test_property(self):
        content = self.client.content.create(name="example")

        # None by default
        assert content.vanity is None

        # Set
        content.vanity = "example"

        # Get
        vanity = content.vanity
        assert vanity == "/example/"

        # Delete
        del content.vanity
        assert content.vanity is None

        # Cleanup
        content.delete()

    def test_destroy(self):
        content = self.client.content.create(name="example")

        # None by default
        assert content.vanity is None

        # Set
        content.vanity = "example"

        # Get
        vanity = content.find_vanity()
        assert vanity
        assert vanity["path"] == "/example/"

        # Delete
        vanity.destroy()
        content.reset_vanity()
        assert content.vanity is None

        # Cleanup
        content.delete()

    def test_all_fields(self):
        content = self.client.content.create(name="example")
        content.vanity = "example"

        vanity = self.client.vanities[0]
        assert vanity["path"] == "/example/"
        assert vanity["content_guid"] == content["guid"]
        assert vanity["created_time"]

        # Cleanup
        content.delete()

    def test_destroy_from_all(self):
        content = self.client.content.create(name="example")
        content.vanity = "example"

        vanity = self.client.vanities[0]
        vanity.destroy()

        assert len(self.client.vanities) == 0

        # Cleanup
        content.delete()

    def test_create_vanity(self):
        first = self.client.content.create(name="first")
        second = self.client.content.create(name="second")

        vanity = first.create_vanity(path="example")
        assert vanity["path"] == "/example/"
        assert vanity["content_guid"] == first["guid"]

        # Force takes the path from the other content item
        vanity = second.create_vanity(path="example", force=True)
        assert vanity["content_guid"] == second["guid"]
        assert [v["content_guid"] for v in self.client.vanities] == [second["guid"]]

        # Cleanup
        first.delete()
        second.delete()

    def test_fetch(self):
        content = self.client.content.create(name="example")
        content.vanity = "example"

        assert [v["path"] for v in self.client.vanities.fetch()] == ["/example/"]

        # Cleanup
        content.delete()

    def test_find_by(self):
        content = self.client.content.create(name="example")
        content.vanity = "example"

        vanity = self.client.vanities.find_by(content_guid=content["guid"])
        assert vanity is not None
        assert vanity["path"] == "/example/"
        assert self.client.vanities.find_by(path="/not-a-vanity/") is None

        vanity = self.client.vanities.find(content["guid"])
        assert vanity["path"] == "/example/"

        vanity.destroy()
        assert len(self.client.vanities) == 0

        # Cleanup
        content.delete()
