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
        id: The numeric id of the object, as used by the game / wiki dumps, or
            None for the few names the dumps know but never assigned an id to.
        internalName: The internal (code) name of the object, e.g. "IronPickaxe".
        localizedNames: Mapping of language code (e.g. "en") to the fully
            localized display name for that language. May be empty if no
            dump contained an entry for this object.
    """

    id: int | None
    internalName: str
    localizedNames: dict[str, str] = msgspec.field(default_factory=dict)
