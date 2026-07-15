# terrariamuzz

An intermediary between Terraria localization data, wiki id/internal-name
dumps, and fuzzy matching libraries. It parses both sources and exposes a
flat, cached array of objects per entity kind (items, projectiles, ...)
ready to be handed to a fuzzy matcher (e.g. `rapidfuzz`, `thefuzz`).

## Data model

Every entry is the same shape:

```python
class GameObjectEntry(msgspec.Struct):
    id: int
    internalName: str
    localizedNames: dict[str, str]   # locale -> localized display name
```

## How loading works

For each entity kind there's an `EntityConfig` (in `config.py`) describing:

- which file under `localization/data/` is its wiki dump (e.g.
  `Iteminfo.data.nameDB.json`)
- which key in that dump maps `{id: internalName}` (e.g.
  `itemInternalNameFromId`)
- a glob pattern (e.g. `Terraria.Localization.Content.*.Items.json`) used to
  find every localization file for that kind, across every locale, under
  `localization/terraria/`
- which top-level key in a localization file maps `{internalName: localizedName}`
  (e.g. `ItemName`)

`loader.py` uses that config generically:

1. Read the dump's `id_key` mapping to build one `GameObjectEntry` per
   `(id, internalName)` pair.
2. Glob every matching localization file, extract the locale from its
   filename (the 4th dot-separated segment, e.g. `en-US` in
   `Terraria.Localization.Content.en-US.Items.json`), and use each file's
   `{internalName: localizedName}` map to fill in `localizedNames[locale]`
   on the matching entry.

Nothing raises on missing or malformed data - missing files, unknown keys,
non-numeric ids (like the dump's `"_dummy"` placeholder), and unmatched
internal names are all skipped silently, so you always get back whatever
could be gathered.

## Usage

```python
import terrariamuzz as tm

items = tm.get_items()
for item in items:
    print(item.id, item.internalName, item.localizedNames.get("en-US"))

# Same shape, currently empty until projectile data files are added under
# localization/data/ and localization/terraria/
projectiles = tm.get_projectiles()
```

Results are cached (`functools.lru_cache`) after the first call. Call
`tm.clear_cache()` if you replace the underlying files at runtime and need
a fresh read.

## Adding dumps

1. Drop the wiki dump under `localization/data/` (e.g.
   `Projectileinfo.data.nameDB.json`) and localization files under
   `localization/terraria/` (e.g.
   `Terraria.Localization.Content.en-US.Projectiles.json`, one per locale).
2. If the naming convention differs from what's already in `config.py`,
   add/adjust an `EntityConfig` there.
3. Add a small cached accessor in `loader.py` (mirroring `get_items`) if one
   doesn't already exist - `PROJECTILE_CONFIG` / `get_projectiles` are
   already wired up and waiting for real data.

## Adding more locales

Just add more `Terraria.Localization.Content.<locale>.Items.json` files
under `localization/terraria/` as they're all picked up automatically by
the glob, keyed by whatever locale their filename encodes.
