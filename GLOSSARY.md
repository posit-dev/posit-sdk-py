# Posit SDK for Python

The language used when designing and discussing the `posit.connect` package: how the things Connect stores are presented to SDK users.

## Language

### Things

**Resource**:
A single thing stored by Connect, such as a content item, user or bundle, presented as a mapping of its fields.
_Avoid_: Record, entity, item, model, object

**Resource sequence**:
The ordered set of **Resources** of one kind in one place, such as all users on a server or all bundles of a content item.
_Avoid_: Manager, collection, resources (as a class name)

### Styles

**Protocol style**:
The way of defining a **Resource** or **Resource sequence** where its public type describes only what callers can do with it, and the code that does it is private.
_Avoid_: New style, generic style

**Classic style**:
The older way of defining a **Resource** or **Resource sequence** as a public concrete class that callers can import and construct.
_Avoid_: Old style, legacy style, BaseResource style

### Vocabulary

**Fetch**:
To ask Connect for the **Resources** in a **Resource sequence**, optionally narrowed by conditions.
_Avoid_: List, find (for many), get all

**Find**:
To ask Connect for the one **Resource** with a given identifier.
_Avoid_: Get, find one, lookup

**Find by**:
To take the first **Resource** in a **Resource sequence** that matches given conditions.
_Avoid_: Find one, search

**Destroy**:
To permanently remove a **Resource** from Connect.
_Avoid_: Delete, remove
