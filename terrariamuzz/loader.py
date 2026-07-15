"""
Loading and parsing logic for terrariamuzz.

Directory layout expected (relative to this package):

    localization/
        data/       -> wiki-database dumps (id <-> internalName <-> name)
        terraria/   -> localization artifacts extracted from the game itself

For each configured entity kind (see config.py) we:

    1. Read the data dump and pull out its {id: internalName} mapping,
       giving us one GameObjectEntry per known id/internalName pair.
    2. Glob every matching localization artifact under localization/terraria
       (one file per locale), extract the locale from the filename, and use
       it to populate each entry's localizedNames dict via internalName
       lookups.

Nothing here raises on missing/malformed data - if a file, key, or entry
can't be found, we simply skip it (or return None), leaving whatever data we
*could* gather intact.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import msgspec

from terrariamuzz.config import ITEM_CONFIG, PROJECTILE_CONFIG, EntityConfig
from terrariamuzz.models import GameObjectEntry

PACKAGE_DIR = Path(__file__).resolve().parent
LOCALIZATION_DIR = PACKAGE_DIR / 'localization'
DATA_DIR = LOCALIZATION_DIR / 'data'
TERRARIA_DIR = LOCALIZATION_DIR / 'terraria'


def extract_locale_from_filename(filename: str) -> str | None:
    """Extracts the locale code from a Terraria localization filename.

    Files are named like:
        Terraria.Localization.Content.en-US.Items.json
        Terraria.Localization.Content.de-DE.Projectiles.json

    Splitting on "." gives:
        ["Terraria", "Localization", "Content", "<locale>", "<Category>", "json"]

    So the locale is always the 4th dot-separated key (index 3). Returns
    None (instead of raising) if the filename doesn't match this shape.
    """
    parts = filename.split('.')
    if len(parts) < 5:
        return None

    locale = parts[3]
    if not locale:
        return None

    return locale


def _load_json_object(path: Path) -> dict | None:
    """Reads and decodes a JSON file into a dict, or None on any failure."""
    if not path.is_file():
        return None

    try:
        data = msgspec.json.decode(path.read_bytes())
    except msgspec.DecodeError:
        return None

    if not isinstance(data, dict):
        return None

    return data


def _load_base_entries(config: EntityConfig) -> dict[str, GameObjectEntry]:
    """Builds {internalName: GameObjectEntry} from the entity's data dump."""
    dump = _load_json_object(DATA_DIR / config.data_dump_filename)
    entries: dict[str, GameObjectEntry] = {}
    if dump is None:
        return entries

    id_to_internal_name = dump.get(config.id_key)
    if not isinstance(id_to_internal_name, dict):
        return entries

    for raw_id, internal_name in id_to_internal_name.items():
        if not isinstance(internal_name, str) or not internal_name:
            continue
        try:
            entry_id = int(raw_id)
        except (TypeError, ValueError):
            # e.g. the "_dummy" placeholder key - not a real entry, skip it.
            continue

        entries[internal_name] = GameObjectEntry(
            id=entry_id,
            internalName=internal_name,
        )

    return entries


def _apply_localizations(config: EntityConfig, entries: dict[str, GameObjectEntry]) -> None:
    """Fills in entries[*].localizedNames in place from every matching
    localization artifact found under localization/terraria."""
    if not TERRARIA_DIR.is_dir():
        return

    for localization_path in sorted(TERRARIA_DIR.glob(config.localization_glob)):
        locale = extract_locale_from_filename(localization_path.name)
        if locale is None:
            continue

        content = _load_json_object(localization_path)
        if content is None:
            continue

        name_map = content.get(config.localization_top_key)
        if not isinstance(name_map, dict):
            continue

        for internal_name, localized_name in name_map.items():
            if not isinstance(localized_name, str):
                continue
            entry = entries.get(internal_name)
            if entry is None:
                # Data dump doesn't know about this internalName - nothing
                # to attach the localization to. Skip rather than raise.
                continue
            entry.localizedNames[locale] = localized_name


def _build_entries(config: EntityConfig) -> tuple[GameObjectEntry, ...]:
    entries = _load_base_entries(config)
    _apply_localizations(config, entries)
    return tuple(entries.values())


@lru_cache(maxsize=None)
def get_items() -> tuple[GameObjectEntry, ...]:
    """Returns the cached array of every item, with id, internalName, and
    whatever localized names could be gathered."""
    return _build_entries(ITEM_CONFIG)


@lru_cache(maxsize=None)
def get_projectiles() -> tuple[GameObjectEntry, ...]:
    """Returns the cached array of every projectile, with id, internalName,
    and whatever localized names could be gathered."""
    return _build_entries(PROJECTILE_CONFIG)


def clear_cache() -> None:
    """Clears cached results of get_items() / get_projectiles(). Mainly
    useful for tests or when localization files change at runtime."""
    get_items.cache_clear()
    get_projectiles.cache_clear()
