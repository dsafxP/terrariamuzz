"""
Configuration describing how to load each "entity kind" (items, projectiles,
...) terrariamuzz supports.

Items and projectiles are structurally identical *once loaded* (id +
internalName + localized names), but the wiki dumps that back them don't
share a single shape:

- Items: a flat {id: internalName} mapping sitting under one dump key
  ("itemInternalNameFromId").
- Projectiles: the dump's top-level keys *are* the ids, each pointing at a
  full object of fields, one of which ("internalName") is what we want.

An EntityConfig captures both the naming differences (filenames, localization
keys) and this structural difference (via `dump_format`), so loader.py can
stay generic across both shapes - and any future one.
"""

from __future__ import annotations

from typing import Literal

import msgspec

# "id_to_internal_name_map": dump[id_key] is a flat {id: internalName} dict.
#     e.g. Iteminfo.data.nameDB.json -> "itemInternalNameFromId"
# "id_keyed_objects": dump's top-level keys are ids, each value is an object;
#     `dump_internal_name_field` names the field holding the internal name.
#     e.g. Projectileinfo.data.json -> {"1": {"internalName": "...", ...}}
DumpFormat = Literal['id_to_internal_name_map', 'id_keyed_objects']


class EntityConfig(msgspec.Struct, frozen=True):
    """Describes how to locate and parse data for one entity kind.

    Attributes:
        name: Short identifier for the entity kind, e.g. "item", "projectile".
        data_dump_filename: Filename (under localization/data) of the wiki
            database dump for this entity kind, e.g. "Iteminfo.data.nameDB.json".
        localization_glob: Glob pattern (matched against files under
            localization/terraria) used to find every localization artifact
            for this entity kind, across every locale, e.g.
            "Terraria.Localization.Content.*.Items.json".
        localization_top_key: Key inside a localization artifact whose value
            is a mapping of {internalName: localizedName}, e.g. "ItemName".
        dump_format: Shape of the data dump - see DumpFormat above.
        id_key: Required when dump_format is "id_to_internal_name_map". Key
            inside the dump whose value is the flat {id: internalName} map,
            e.g. "itemInternalNameFromId".
        dump_internal_name_field: Used when dump_format is "id_keyed_objects".
            Field name inside each per-id object that holds the internal
            name, e.g. "internalName".
    """

    name: str
    data_dump_filename: str
    localization_glob: str
    localization_top_key: str
    dump_format: DumpFormat = 'id_to_internal_name_map'
    id_key: str | None = None
    dump_internal_name_field: str = 'internalName'


ITEM_CONFIG = EntityConfig(
    name='item',
    data_dump_filename='Iteminfo.data.nameDB.json',
    localization_glob='Terraria.Localization.Content.*.Items.json',
    localization_top_key='ItemName',
    dump_format='id_to_internal_name_map',
    id_key='itemInternalNameFromId',
)

PROJECTILE_CONFIG = EntityConfig(
    name='projectile',
    data_dump_filename='Projectileinfo.data.json',
    localization_glob='Terraria.Localization.Content.*.Projectiles.json',
    localization_top_key='ProjectileName',
    dump_format='id_keyed_objects',
    dump_internal_name_field='internalName',
)

# GetBuffInfo.json is produced by scripts/wiki_buff_dump_converter.py from
# the wiki's DPL buff dump - see that script for the source format. Its
# shape mirrors the projectile dump (top-level keys are ids, each value is
# an object of fields), except the internal-name field is called "iname"
# rather than "internalName".
BUFF_CONFIG = EntityConfig(
    name='buff',
    data_dump_filename='GetBuffInfo.json',
    localization_glob='Terraria.Localization.Content.*.Game.json',
    localization_top_key='BuffName',
    dump_format='id_keyed_objects',
    dump_internal_name_field='iname',
)
