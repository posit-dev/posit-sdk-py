"""Field matchers shared by the OAuth `find_by` methods."""

from __future__ import annotations

import re

from typing_extensions import TYPE_CHECKING

if TYPE_CHECKING:
    from ..resources import Resource


def matches_exact(resource: Resource, key: str, value: str) -> bool:
    item_value = resource.get(key)
    return isinstance(item_value, str) and item_value == value


def matches_pattern(resource: Resource, key: str, pattern: str) -> bool:
    item_value = resource.get(key)
    return isinstance(item_value, str) and re.search(pattern, item_value) is not None


def contains_key_values(resource: Resource, key: str, value: dict) -> bool:
    item_value = resource.get(key)
    return isinstance(item_value, dict) and all(item_value.get(k) == v for k, v in value.items())
