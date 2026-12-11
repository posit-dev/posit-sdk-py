from posit import connect


class TestTags:
    @classmethod
    def setup_class(cls):
        cls.client = connect.Client()
        cls.contentA = cls.client.content.create(name="Content_A")
        cls.contentB = cls.client.content.create(name="Content_B")
        cls.contentC = cls.client.content.create(name="Content_C")

    @classmethod
    def teardown_class(cls):
        assert len(cls.client.tags) == 0
        cls.contentA.destroy()
        cls.contentB.destroy()
        cls.contentC.destroy()
        assert len(cls.client.content.find()) == 0

    def test_tags(self):
        tags = self.client.tags
        assert len(tags) == 0

    def test_tags_create_destroy(self):
        tagA = self.client.tags.create(name="tagA")
        tagB = self.client.tags.create(name="tagB")
        tagC = self.client.tags.create(name="tagC", parent=tagA)

        assert len(self.client.tags) == 3

        tagA.destroy()
        tagB.destroy()
        ## Deleted when tag A is deleted
        # tagC.destroy()

        assert len(self.client.tags) == 0

    def test_tag_descendants(self):
        tagA = self.client.tags.create(name="tagA")
        tagB = self.client.tags.create(name="tagB")
        tagC = self.client.tags.create(name="tagC", parent=tagA)
        tagD = self.client.tags.create(name="tagD", parent=tagC)

        assert list(tagA.descendants) == [tagC, tagD]

        assert len(tagB.descendants) == 0
        assert list(tagC.descendants) == [tagD]

        # cleanup
        tagA.destroy()
        tagB.destroy()
        assert len(self.client.tags) == 0

    def test_tag_children(self):
        tagA = self.client.tags.create(name="tagA_children")
        tagB = self.client.tags.create(name="tagB_children")
        tagC = self.client.tags.create(name="tagC_children", parent=tagA)
        tagD = self.client.tags.create(name="tagD_children", parent=tagC)

        assert list(tagA.children) == [tagC]
        assert list(tagB.children) == []
        assert list(tagC.children) == [tagD]

        # cleanup
        tagA.destroy()
        tagB.destroy()
        assert len(self.client.tags) == 0

    def test_tag_parent(self):
        tagA = self.client.tags.create(name="tagA_parent")
        tagB = self.client.tags.create(name="tagB_parent")
        tagC = self.client.tags.create(name="tagC_parent", parent=tagA)
        tagD = self.client.tags.create(name="tagD_parent", parent=tagC)

        assert tagA.parent is None
        assert tagB.parent is None
        assert tagC.parent == tagA
        assert tagD.parent == tagC

        # cleanup
        tagA.destroy()
        tagB.destroy()
        assert len(self.client.tags) == 0

    def test_content_item_tags(self):
        tagRoot = self.client.tags.create(name="tagRoot_content_item_tags")
        tagA = self.client.tags.create(name="tagA_content_item_tags", parent=tagRoot)
        tagB = self.client.tags.create(name="tagB_content_item_tags", parent=tagRoot)
        tagC = self.client.tags.create(name="tagC_content_item_tags", parent=tagA)
        tagD = self.client.tags.create(name="tagD_content_item_tags", parent=tagC)

        assert len(self.contentA.tags) == 0

        self.contentA.tags.add(tagD)
        self.contentA.tags.add(tagB)

        # tagB, tagD, tagC (parent of tagD), tagA (parent of tagC)
        # tagD + tagC
        # tagRoot is considered a "category" and is "not a tag"
        assert len(self.contentA.tags) == 4

        # Removes tagB
        self.contentA.tags.remove(tagB)
        assert len(self.contentA.tags) == 4 - 1

        # Removes tagC and tagD (parent of tagC)
        self.contentA.tags.remove(tagC)
        assert len(self.contentA.tags) == 4 - 1 - 2

        # cleanup
        tagRoot.destroy()
        assert len(self.client.tags) == 0

    def test_tag_content_items(self):
        tagRoot = self.client.tags.create(name="tagRoot_tag_content_items")
        tagA = self.client.tags.create(name="tagA_tag_content_items", parent=tagRoot)
        tagB = self.client.tags.create(name="tagB_tag_content_items", parent=tagRoot)
        tagC = self.client.tags.create(name="tagC_tag_content_items", parent=tagA)
        tagD = self.client.tags.create(name="tagD_tag_content_items", parent=tagC)

        assert len(tagA.content) == 0
        assert len(tagB.content) == 0
        assert len(tagC.content) == 0
        assert len(tagD.content) == 0

        self.contentA.tags.add(tagD)
        self.contentA.tags.add(tagB)

        self.contentB.tags.add(tagA)
        self.contentB.tags.add(tagC)

        self.contentC.tags.add(tagC)

        assert len(self.contentA.tags) == 4
        assert len(self.contentB.tags) == 2
        assert len(self.contentC.tags) == 2

        assert len(tagA.content) == 3
        assert len(tagB.content) == 1
        assert len(tagC.content) == 3

        # Make sure unique content items are found
        content_items = tagA.content
        assert len(content_items) == 3

        content_item_guids = {content_item["guid"] for content_item in content_items}
        assert content_item_guids == {
            self.contentA["guid"],
            self.contentB["guid"],
            self.contentC["guid"],
        }

        # Update tag
        tagD.update(name="tagD_updated")
        assert tagD["name"] == "tagD_updated"
        assert self.client.tags.find(tagD["id"])["name"] == "tagD_updated"

        tagD.update(parent=tagB)
        assert tagD["parent_id"] == tagB["id"]
        assert self.client.tags.find(tagD["id"])["parent_id"] == tagB["id"]

        # Cleanup
        self.contentA.tags.remove(tagRoot)
        self.contentB.tags.remove(tagRoot)
        self.contentC.tags.remove(tagRoot)

        assert len(tagA.content) == 0
        assert len(tagB.content) == 0
        assert len(tagC.content) == 0
        assert len(tagD.content) == 0

        tagRoot.destroy()
        assert len(self.client.tags) == 0

    def test_tags_find_by_name_and_parent(self):
        tagA = self.client.tags.create(name="tagA_find")
        tagB = self.client.tags.create(name="tagB_find", parent_id=tagA["id"])

        assert self.client.tags.fetch(name="tagA_find") == [tagA]
        assert self.client.tags.fetch(parent=tagA) == [tagB]
        assert self.client.tags.fetch(parent_id=tagA["id"]) == [tagB]
        assert self.client.tags.fetch(name="tagB_find", parent=tagA) == [tagB]
        assert self.client.tags.fetch(name="missing") == []

        assert self.client.tags.find_by(name="tagB_find") == tagB
        assert self.client.tags.find_by(name="tagB_find", parent=tagA) == tagB
        assert self.client.tags.find_by(name="missing") is None

        # cleanup
        tagA.destroy()
        assert len(self.client.tags) == 0

    def test_tag_update_parent_id(self):
        tagA = self.client.tags.create(name="tagA_update")
        tagB = self.client.tags.create(name="tagB_update", parent=tagA)
        tagC = self.client.tags.create(name="tagC_update", parent=tagA)

        tagC.update(parent_id=tagB["id"])
        assert tagC["parent_id"] == tagB["id"]
        assert self.client.tags.find(tagC["id"])["parent_id"] == tagB["id"]

        # cleanup
        tagA.destroy()
        assert len(self.client.tags) == 0

    def test_content_item_tags_by_id(self):
        tagRoot = self.client.tags.create(name="tagRoot_by_id")
        tagA = self.client.tags.create(name="tagA_by_id", parent=tagRoot)

        self.contentA.tags.add(tagA["id"])
        assert list(self.contentA.tags) == [tagA]

        self.contentA.tags.remove(tagA["id"])
        assert list(self.contentA.tags) == []

        # cleanup
        tagRoot.destroy()
        assert len(self.client.tags) == 0
