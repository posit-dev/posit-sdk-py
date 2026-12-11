from posit import connect


class TestGroups:
    @classmethod
    def setup_class(cls):
        cls.client = connect.Client()
        cls.group = cls.client.groups.create(name="Friends")

    @classmethod
    def teardown_class(cls):
        cls.group.destroy()
        assert len(cls.client.groups) == 0

    def test_count(self):
        assert len(self.client.groups) == 1

    def test_find(self):
        assert self.client.groups.find(self.group["guid"])["name"] == "Friends"

    def test_fetch(self):
        groups = list(self.client.groups.fetch())
        assert len(groups) == 1
        for key, value in self.group.items():
            assert groups[0][key] == value

    def test_fetch_prefix(self):
        assert [group["guid"] for group in self.client.groups.fetch(prefix="fri")] == [
            self.group["guid"]
        ]
        assert list(self.client.groups.fetch(prefix="nobody")) == []

    def test_first(self):
        group = next(iter(self.client.groups), None)
        assert group is not None
        for key, value in self.group.items():
            assert group[key] == value

    def test_find_by_prefix(self):
        group = self.client.groups.find_by(prefix="fri")
        assert group is not None
        assert group["guid"] == self.group["guid"]
        assert self.client.groups.find_by(prefix="nobody") is None


class TestGroupMembers:
    @classmethod
    def setup_class(cls):
        cls.client = client = connect.Client()
        cls.group = client.groups.create(name="Members")
        cls.aron = client.users.create(
            username="aron",
            email="aron@example.com",
            password="s3cur3p@ssword",
        )
        cls.bill = client.users.create(
            username="bill",
            email="bill@example.com",
            password="s3cur3p@ssword",
        )

    def test_members(self):
        assert len(self.group.members) == 0
        assert list(self.group.members.fetch()) == []

        self.group.members.add(self.aron)
        self.group.members.add(user_guid=self.bill["guid"])
        assert len(self.group.members) == 2

        members = self.group.members
        assert {member["guid"] for member in members} == {self.aron["guid"], self.bill["guid"]}

        # A member is a user, addressed under the server's users.
        aron = next(member for member in members if member["guid"] == self.aron["guid"])
        aron.update(first_name="Aron")
        assert self.client.users.find(self.aron["guid"])["first_name"] == "Aron"

        self.group.members.remove(self.aron)
        self.group.members.remove(user_guid=self.bill["guid"])
        assert len(self.group.members) == 0

    def test_destroy(self):
        group = self.client.groups.create(name="Doomed")
        group.destroy()
        assert list(self.client.groups.fetch(prefix="Doomed")) == []
