"""
Configuration describing how to load each "entity kind" (items, projectiles,
...) terrariamuzz supports.

Everything lives in one combined dump per language
(`terrariamuzz/localization/db-<language>.json`, fetched by
`scripts/fetch_wiki_dumps.py` from the terraria wiki), shaped like:

    {
      "BuffName":       {"Regeneration": "Regeneration", ...},
      "ItemName":       {"IronPickaxe": "Iron Pickaxe", ...},
      "ProjectileName": {"AdamantiteChainsaw": "Adamantite Chainsaw", ...},
      "ids": {
        "buff":       {"Regeneration": 2, ...},
        "item":       {"IronPickaxe": 1, ...},
        "projectile": {"AdamantiteChainsaw": 61, ...}
      }
    }

Because one file holds every language's worth of every category, an entity kind
only has to say *which* two parts of it are its own: the category holding its
localized names, and its `name`, which is also the key of its id table. An
EntityConfig captures both, so loader.py stays generic - and any new kind is
one more constant here.
"""

from __future__ import annotations

import msgspec


class EntityConfig(msgspec.Struct, frozen=True):
    """Describes where an entity kind's names and ids live in a combined dump.

    Attributes:
        name: Short identifier for the entity kind, e.g. "item", "projectile".
            Doubles as the key of its table under the dump's "ids" section.
        localization_top_key: Category of the combined dump holding this kind's
            `{internalName: localizedName}` map, e.g. "ItemName".
    """

    name: str
    localization_top_key: str


ITEM_CONFIG = EntityConfig(name='item', localization_top_key='ItemName')

PROJECTILE_CONFIG = EntityConfig(name='projectile', localization_top_key='ProjectileName')

BUFF_CONFIG = EntityConfig(name='buff', localization_top_key='BuffName')
