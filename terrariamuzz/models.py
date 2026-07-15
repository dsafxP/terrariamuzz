"""
Core data models shared by every "entity kind" terrariamuzz knows about
(items, projectiles, ...).

We deliberately keep a single, generic Struct instead of one per entity kind,
since items and projectiles share the exact same shape: a numeric id, an
internal (code) name, and a locale -> localized name mapping.
"""

from __future__ import annotations

import msgspec


class GameObjectEntry(msgspec.Struct):
    """A single fuzzy-matchable game object (item, projectile, ...).

    Attributes:
        id: The numeric id of the object, as used by the game / wiki dumps.
        internalName: The internal (code) name of the object, e.g. "IronPickaxe".
        localizedNames: Mapping of locale code (e.g. "en-US") to the fully
            localized display name for that locale. May be empty if no
            localization file contained an entry for this object.
    """

    id: int
    internalName: str
    localizedNames: dict[str, str] = msgspec.field(default_factory=dict)
