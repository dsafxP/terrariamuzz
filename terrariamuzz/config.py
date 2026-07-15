"""
Configuration describing how to load each "entity kind" (items, projectiles,
...) terrariamuzz supports.

Items and projectiles are structurally identical (id + internalName +
localized names), but they live in differently-named data dump files, use
differently-named keys inside those dumps, and are localized in differently
named/keyed files. An EntityConfig captures exactly those differences so the
loading logic in loader.py can stay generic.
"""

from __future__ import annotations

import msgspec


class EntityConfig(msgspec.Struct, frozen=True):
    """Describes how to locate and parse data for one entity kind.

    Attributes:
        name: Short identifier for the entity kind, e.g. "item", "projectile".
        data_dump_filename: Filename (under localization/data) of the wiki
            database dump for this entity kind, e.g. "Iteminfo.data.nameDB.json".
        id_key: Key inside the data dump whose value is a mapping of
            {id: internalName}, e.g. "itemInternalNameFromId".
        localization_glob: Glob pattern (matched against files under
            localization/terraria) used to find every localization artifact
            for this entity kind, across every locale, e.g.
            "Terraria.Localization.Content.*.Items.json".
        localization_top_key: Key inside a localization artifact whose value
            is a mapping of {internalName: localizedName}, e.g. "ItemName".
    """

    name: str
    data_dump_filename: str
    id_key: str
    localization_glob: str
    localization_top_key: str


ITEM_CONFIG = EntityConfig(
    name='item',
    data_dump_filename='Iteminfo.data.nameDB.json',
    id_key='itemInternalNameFromId',
    localization_glob='Terraria.Localization.Content.*.Items.json',
    localization_top_key='ItemName',
)

# Projectiles are not shipped with sample data yet, but the wiki dump/
# localization artifacts follow the exact same naming convention as items,
# just with "Projectile" swapped in for "Item". Loader code needs no changes
# to support this once the corresponding files are dropped into place.
PROJECTILE_CONFIG = EntityConfig(
    name='projectile',
    data_dump_filename='Projectileinfo.data.nameDB.json',
    id_key='projectileInternalNameFromId',
    localization_glob='Terraria.Localization.Content.*.Projectiles.json',
    localization_top_key='ProjectileName',
)
