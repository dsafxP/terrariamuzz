"""
Loading and parsing logic for terrariamuzz.

Data layout (relative to this package):

    localization/
        db-<language>.json -> combined wiki dump: every localization category
                              of one language, plus the shared id tables

Each such file is `{category: {internalName: localizedName}}` plus an "ids"
section of `{entity kind: {internalName: id}}` tables - e.g. `ItemName` and the
`item` id table describe the same objects from two angles. Files are produced
by `scripts/fetch_wiki_dumps.py`.

For each configured entity kind (see config.py) we walk every language dump
and build one GameObjectEntry per internal name any language names: the id comes
from the kind's id table, the localized names from each language's category.

Nothing here raises on missing/malformed data - if a file, key, or entry can't
be found, we simply skip it (or return None), leaving whatever data we *could*
gather intact.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import msgspec

from terrariamuzz.config import BUFF_CONFIG, ITEM_CONFIG, PROJECTILE_CONFIG, EntityConfig
from terrariamuzz.models import GameObjectEntry

PACKAGE_DIR = Path(__file__).resolve().parent
LOCALIZATION_DIR = PACKAGE_DIR / 'localization'

# Combined dumps are named after the wiki's language codes, e.g. "db-en.json".
DUMP_GLOB = 'db-*.json'
DUMP_PREFIX = 'db-'

# Key of the id tables inside a combined dump.
IDS_KEY = 'ids'


def extract_language_from_filename(filename: str) -> str | None:
    """Extracts the language code from a combined dump filename.

    Files are named after the wiki pages they come from:
        db-en.json -> "en"
        db-ru.json -> "ru"

    Everything between the "db-" prefix and the extension is the language, so
    hyphenated codes survive intact. Returns None (instead of raising) if the
    filename doesn't match that shape.
    """
    stem, dot, extension = filename.rpartition('.')
    if not dot or extension.lower() != 'json' or not stem.startswith(DUMP_PREFIX):
        return None

    return stem[len(DUMP_PREFIX) :] or None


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


@lru_cache(maxsize=None)
def _language_dumps() -> tuple[tuple[str, dict], ...]:
    """Every combined dump under localization/, as (language, dump) pairs,
    ordered by language so results are deterministic.

    Both halves of a pair are required to make sense of the file, so a dump
    with no language in its name, or one that fails to parse, is skipped.
    """
    if not LOCALIZATION_DIR.is_dir():
        return ()

    dumps: list[tuple[str, dict]] = []
    for path in sorted(LOCALIZATION_DIR.glob(DUMP_GLOB)):
        language = extract_language_from_filename(path.name)
        dump = _load_json_object(path)
        if language is None or dump is None:
            continue
        dumps.append((language, dump))

    return tuple(dumps)


def get_languages() -> tuple[str, ...]:
    """Returns the languages a combined dump is available for, e.g.
    ("en", "ru") - the keys of every entry's `localizedNames`."""
    return tuple(language for language, _ in _language_dumps())


def _ids_table(dump: dict, config: EntityConfig) -> dict[str, int]:
    """Pulls an entity kind's `{internalName: id}` table out of a dump,
    skipping ids that aren't usable numbers."""
    ids = dump.get(IDS_KEY)
    if not isinstance(ids, dict):
        return {}

    table = ids.get(config.name)
    if not isinstance(table, dict):
        return {}

    return {
        internal_name: entry_id
        for internal_name, entry_id in table.items()
        if isinstance(internal_name, str)
        and internal_name
        and isinstance(entry_id, int)
        and not isinstance(entry_id, bool)
    }


def _name_table(dump: dict, config: EntityConfig) -> dict[str, str]:
    """Pulls an entity kind's `{internalName: localizedName}` map out of a
    dump, skipping names that aren't usable non-empty strings."""
    names = dump.get(config.localization_top_key)
    if not isinstance(names, dict):
        return {}

    return {
        internal_name: localized_name
        for internal_name, localized_name in names.items()
        if isinstance(internal_name, str)
        and internal_name
        and isinstance(localized_name, str)
        and localized_name
    }


def _build_entries(config: EntityConfig) -> tuple[GameObjectEntry, ...]:
    """Builds one entry per internal name any language names for this kind.

    Ids are language independent, so they're collected from every dump up
    front; a name missing from one dump's id table can still get its id from
    another's.
    """
    dumps = _language_dumps()

    ids: dict[str, int] = {}
    for _, dump in dumps:
        for internal_name, entry_id in _ids_table(dump, config).items():
            ids.setdefault(internal_name, entry_id)

    entries: dict[str, GameObjectEntry] = {}
    for language, dump in dumps:
        for internal_name, localized_name in _name_table(dump, config).items():
            entry = entries.get(internal_name)
            if entry is None:
                entry = GameObjectEntry(id=ids.get(internal_name), internalName=internal_name)
                entries[internal_name] = entry
            entry.localizedNames[language] = localized_name

    # Entries with an id sort by it, ascending; the rest (a name some dump
    # knows but never gave an id to) go last, alphabetically, since they have
    # no place in the id order. Still worth exposing: it's a name people can
    # search for.
    return tuple(
        sorted(
            entries.values(),
            key=lambda entry: (entry.id is None, entry.id, entry.internalName),
        )
    )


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


@lru_cache(maxsize=None)
def get_buffs() -> tuple[GameObjectEntry, ...]:
    """Returns the cached array of every buff/debuff, with id, internalName,
    and whatever localized names could be gathered."""
    return _build_entries(BUFF_CONFIG)


def clear_cache() -> None:
    """Clears cached results of get_items() / get_projectiles() /
    get_buffs(). Mainly useful for tests or when localization files change
    at runtime."""
    get_items.cache_clear()
    get_projectiles.cache_clear()
    get_buffs.cache_clear()
    _language_dumps.cache_clear()
