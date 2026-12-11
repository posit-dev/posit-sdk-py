from __future__ import annotations

import pytest
from typing_extensions import TYPE_CHECKING

from posit import connect

if TYPE_CHECKING:
    from posit.connect.content import ContentItem


class TestContentPermissions:
    content: ContentItem

    @classmethod
    def setup_class(cls):
        cls.client = connect.Client()
        cls.content = cls.client.content.create(name="example")

        cls.user_aron = cls.client.users.create(
            username="permission_aron",
            email="permission_aron@example.com",
            password="permission_s3cur3p@ssword",
        )
        cls.user_bill = cls.client.users.create(
            username="permission_bill",
            email="permission_bill@example.com",
            password="permission_s3cur3p@ssword",
        )

        cls.group_friends = cls.client.groups.create(name="Friends")

    @classmethod
    def teardown_class(cls):
        cls.content.delete()
        assert cls.client.content.count() == 0

        cls.group_friends.delete()
        assert cls.client.groups.count() == 0

    def teardown_method(self):
        for permission in self.content.permissions.find():
            permission.destroy()

    def principal_guids(self):
        return [permission["principal_guid"] for permission in self.content.permissions.find()]

    def test_starts_empty(self):
        assert self.content.permissions.find() == []
        assert self.content.permissions.count() == 0

    def test_create_with_principal_fields(self):
        permission = self.content.permissions.create(
            principal_guid=self.user_aron["guid"],
            principal_type="user",
            role="viewer",
        )

        assert permission["id"]
        assert permission["content_guid"] == self.content["guid"]
        assert permission["principal_guid"] == self.user_aron["guid"]
        assert permission["principal_type"] == "user"
        assert permission["role"] == "viewer"

    def test_create_with_user(self):
        permission = self.content.permissions.create(self.user_aron, role="viewer")

        assert permission["principal_guid"] == self.user_aron["guid"]
        assert permission["principal_type"] == "user"
        assert permission["role"] == "viewer"

    def test_create_with_group(self):
        permission = self.content.permissions.create(self.group_friends, role="owner")

        assert permission["principal_guid"] == self.group_friends["guid"]
        assert permission["principal_type"] == "group"
        assert permission["role"] == "owner"

    def test_read_all(self):
        self.content.permissions.create(self.user_aron, role="viewer")
        self.content.permissions.create(self.group_friends, role="owner")

        assert self.principal_guids() == [self.user_aron["guid"], self.group_friends["guid"]]
        assert self.content.permissions.count() == 2

    def test_read_matching(self):
        self.content.permissions.create(self.user_aron, role="viewer")
        self.content.permissions.create(self.group_friends, role="owner")

        owners = self.content.permissions.find(role="owner")
        assert [permission["principal_guid"] for permission in owners] == [
            self.group_friends["guid"]
        ]

    def test_read_first_match(self):
        self.content.permissions.create(self.user_aron, role="viewer")
        self.content.permissions.create(self.group_friends, role="owner")

        permission = self.content.permissions.find_one(principal_type="group")
        assert permission is not None
        assert permission["principal_guid"] == self.group_friends["guid"]

        assert self.content.permissions.find_one(principal_guid=self.user_bill["guid"]) is None

    def test_read_by_id(self):
        created = self.content.permissions.create(self.user_aron, role="viewer")

        permission = self.content.permissions.get(created["id"])

        assert permission == created

    def test_update_role(self):
        permission = self.content.permissions.create(self.group_friends, role="owner")

        permission.update(role="viewer")

        assert permission["role"] == "viewer"
        assert self.content.permissions.get(permission["id"])["role"] == "viewer"

    def test_destroy_permission(self):
        permission = self.content.permissions.create(self.user_aron, role="viewer")

        permission.destroy()

        assert self.principal_guids() == []

    def test_destroy_by_id(self):
        permission = self.content.permissions.create(self.user_aron, role="viewer")

        self.content.permissions.destroy(permission["id"])

        assert self.principal_guids() == []

    def test_destroy_by_permission(self):
        permission = self.content.permissions.create(self.user_aron, role="viewer")

        self.content.permissions.destroy(permission)

        assert self.principal_guids() == []

    def test_destroy_by_user_and_group(self):
        self.content.permissions.create(self.user_aron, role="viewer")
        self.content.permissions.create(self.group_friends, role="owner")

        self.content.permissions.destroy(self.user_aron)
        assert self.principal_guids() == [self.group_friends["guid"]]

        self.content.permissions.destroy(self.group_friends)
        assert self.principal_guids() == []

    def test_destroy_principal_without_permission(self):
        with pytest.raises(ValueError):
            self.content.permissions.destroy(self.user_bill)
