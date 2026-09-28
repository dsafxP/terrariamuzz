# terrariamuzz

An intermediary between Terraria localization data, wiki id/internal-name dumps, and fuzzy matching libraries.

It parses both sources and exposes a flat, cached array of objects per entity kind (items, projectiles, ...) ready to be handed to a fuzzy matcher.

## Data model

Every entry is the same shape:

```python
class GameObjectEntry(msgspec.Struct):
    id: int | None
    internalName: str
    localizedNames: dict[str, str]   # language -> localized display name
```

`id` is `None` for the handful of names the wiki knows but never assigned an id to. `localizedNames` is keyed by the wiki's language code (`en`, `ru`, ...), and holds a language only where that language's dump names the object - the Russian dump in particular is a partial translation, so most entries have `en` plus sometimes `ru`.

Entries are ordered by id, with the id-less ones last, alphabetically.

## The dumps

Everything comes from the [Terraria wiki](https://terraria.wiki.gg), as one combined dump per language under `terrariamuzz/localization/`:

```
db-en.json, db-ru.json
```

The wiki's `Module:GameText/db-<language>.json` pages hold *every* text category at once (`ItemName`, `ProjectileName`, `BuffName`, `NPCName`, ...) as `{category: {internalName: text}}`. They carry no numeric ids, so the fetch script merges the wiki's id tables in as an `ids` section of the same file:

```json
{
  "BuffName":       {"Regeneration": "Регенерация", ...},
  "ItemName":       {"IronPickaxe": "Железная кирка", ...},
  "ProjectileName": {"AdamantiteChainsaw": "Адамантитовая бензопила", ...},
  "ids": {
    "buff":       {"Regeneration": 2, ...},
    "item":       {"IronPickaxe": 1, ...},
    "projectile": {"AdamantiteChainsaw": 61, ...}
  }
}
```

| ids from | wiki source |
| --- | --- |
| `item` | `Module:Iteminfo/luadata` |
| `projectile` | `Module:Projectileinfo/data` |
| `buff` | the `Buff IDs` page |

### Refreshing them

```bash
python scripts/fetch_wiki_dumps.py                  # refresh en + ru
python scripts/fetch_wiki_dumps.py -l en -l fr      # other languages
python scripts/fetch_wiki_dumps.py --dry-run        # report, write nothing
```

It minimizes what it writes: only the categories the package reads, no empty names, no ids that no language can name, and compact sorted JSON. Requests are spaced out and retried with backoff, since the wiki rate limits by IP.

## How loading works

For each entity kind there's an `EntityConfig` (in `config.py`) naming the two parts of a dump that belong to it: the category holding its `{internalName: localizedName}` map (`ItemName`) and its `name`, which is also the key of its table under `ids` (`item`).

`loader.py` uses that config generically, walking every `db-*.json` file (the language comes from the filename, e.g. `en` in `db-en.json`):

1. Collect each kind's id table from every dump.
2. For every internal name any language names, build one `GameObjectEntry`: id from the id table (`None` if absent), and `localizedNames[language]` from each dump that names it.

## Usage

```python
import terrariamuzz as tm

tm.get_languages()   # ('en', 'ru')

items = tm.get_items()

for item in items:
    print(item.id, item.internalName, item.localizedNames.get("en"))

projectiles = tm.get_projectiles()
buffs = tm.get_buffs()
```

Results are cached (`functools.lru_cache`) after the first call. Call `tm.clear_cache()` if you replace the underlying files at runtime and need a fresh read.

## Adding an entity kind

1. Add an `EntityConfig` in `config.py` naming its category and its `ids` key.
2. Add that category to `CATEGORIES` in `scripts/fetch_wiki_dumps.py` and its id source to `_entity_ids()`, then re-run the script.
3. Add a cached accessor in `loader.py` (mirroring `get_items`) and export it from `__init__.py`.

Nothing raises on missing or malformed data, so a dump that hasn't been refreshed yet just yields fewer entries instead of failing.

## Adding more languages

Run `python scripts/fetch_wiki_dumps.py -l <code>` for the wiki's language code (`de`, `es`, `fr`, `it`, `ja`, `ko`, `pl`, `pt`, `uk`, `zh`, ...). The new `db-<code>.json` is picked up automatically - no config change needed.
