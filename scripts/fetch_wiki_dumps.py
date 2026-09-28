#!/usr/bin/env python3
"""
fetch_wiki_dumps.py

Fetches the terraria wiki's combined localization dumps and turns them into the
minimized per-language files the package actually reads
(`terrariamuzz/localization/db-<language>.json`).

The wiki keeps one page per language holding *every* text category at once
(`Module:GameText/db-en.json` and friends). Each page is
`{category: {internalName: text}}` - e.g. `ItemName` maps
`"IronPickaxe" -> "Iron Pickaxe"` (en) or `"Железная кирка"` (ru). That single
file replaces the old layout, which needed one file per language *per category*
(`Terraria.Localization.Content.en-US.Items.json`, `...Projectiles.json`, ...).

Those dumps carry no numeric ids though, so this script also grabs the wiki's
id tables and merges them into an "ids" section of the same file:

    items        Module:Iteminfo/luadata     (Lua, id -> {...,"internalName"})
    projectiles  Module:Projectileinfo/data  (Lua, id -> {...,"internalName"})
    buffs        Buff IDs                    (HTML table, ID + internal name)

The result is a single self-contained file per language:

    {
      "BuffName":       {"Regeneration": "Регенерация", ...},
      "ItemName":       {...},
      "ProjectileName": {...},
      "ids": {
        "buff":       {"Regeneration": 2, ...},
        "item":       {"IronPickaxe": 1, ...},
        "projectile": {"AdamantiteChainsaw": 923, ...}
      }
    }

Minimization, in order:
    * only the categories the package reads are kept (CATEGORIES below);
    * names that are empty are dropped - they can only be placeholders (the
      "None" projectile, untranslated leftovers), never display names;
    * only the ids some language can name are kept, the same set in every file;
    * output is compact (no indentation), sorted, UTF-8, one trailing newline.

The id tables are language independent, so they are fetched once and shared by
every language file. Requests are spaced out and retried with backoff, since the
wiki rate limits by IP.

Usage:
    python scripts/fetch_wiki_dumps.py                  # refresh en + ru
    python scripts/fetch_wiki_dumps.py -l en -l fr      # other languages
    python scripts/fetch_wiki_dumps.py --dry-run        # report, write nothing
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections.abc import Callable, Iterator
from html.parser import HTMLParser
from pathlib import Path
from typing import NamedTuple
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

WIKI_URL = 'https://terraria.wiki.gg'

# The wiki asks API users to identify themselves; requests without a real
# user agent get rate limited (and then fail) very quickly.
USER_AGENT = 'terrariamuzz-dump-fetcher/1.0 (https://github.com/terrariamuzz)'

# Languages dumped unless told otherwise - must match the dump files the
# loader globs (`db-*.json`), not Terraria's own locale codes ("en", not
# "en-US", since that's what the wiki names its pages after).
DEFAULT_LANGUAGES = ('en', 'ru')

# Seconds to wait between requests, to stay well clear of the wiki's rate limit.
REQUEST_DELAY = 1.0

# How long to back off after a 429 before retrying the same request. The wiki
# rate limits per IP over a window rather than per request, so a retry can only
# help if we wait it out; after the last one, give up.
RETRY_DELAYS = (10.0, 30.0, 60.0, 120.0)

# Key holding the id tables in each written file.
IDS_KEY = 'ids'

# Localization categories kept in the output, i.e. the
# `localization_top_key` of every EntityConfig in terrariamuzz/config.py.
# Keep in sync: terrariamuzz's tests assert each config's key is present in the
# packaged dumps.
CATEGORIES = ('BuffName', 'ItemName', 'ProjectileName')


def _wiki_page_url(title: str, *, raw: bool = True) -> str:
    """URL of a wiki page, by default its raw (wikitext) source."""
    url = f'{WIKI_URL}/wiki/{quote(title, safe="")}'
    return f'{url}?action=raw' if raw else url


def fetch(url: str) -> str:
    """Downloads url and returns its decoded body, raising on any failure.

    A 429 is retried with backoff, since it only means "too many requests, come
    back later" - the very next request may well succeed.
    """
    request = Request(url, headers={'User-Agent': USER_AGENT})

    for delay in (*RETRY_DELAYS, None):
        if delay is not None:
            print(f'  rate limited, retrying in {delay:.0f}s ...', file=sys.stderr)
            time.sleep(delay)

        try:
            with urlopen(request, timeout=60) as response:
                return response.read().decode('utf-8')
        except HTTPError as exc:
            if exc.code != 429:
                raise RuntimeError(f'GET {url} failed: HTTP {exc.code} {exc.reason}') from exc
        except URLError as exc:
            raise RuntimeError(f'GET {url} failed: {exc.reason}') from exc

    raise RuntimeError(f'GET {url} failed: still rate limited after {len(RETRY_DELAYS)} retries')


# --------------------------------------------------------------------------- #
# Ids: parsing the wiki's id tables
# --------------------------------------------------------------------------- #

_LUA_ESCAPES = {
    'a': '\a',
    'b': '\b',
    'f': '\f',
    'n': '\n',
    'r': '\r',
    't': '\t',
    'v': '\v',
    '\\': '\\',
    '"': '"',
    "'": "'",
    '\n': '\n',
}


def _unescape_lua_string(value: str) -> str:
    """Resolves the escape sequences of a Lua string literal body."""
    out: list[str] = []
    index = 0

    while index < len(value):
        char = value[index]
        if char != '\\':
            out.append(char)
            index += 1
            continue

        index += 1
        if index >= len(value):
            break

        escape = value[index]
        if escape.isdigit():  # \ddd, up to three decimal digits
            end = index
            while end < len(value) and end - index < 3 and value[end].isdigit():
                end += 1
            out.append(chr(int(value[index:end])))
            index = end
            continue

        if escape == 'x':  # \xNN, up to two hex digits
            end = index + 1
            while (
                end < len(value) and end - index - 1 < 2 and value[end] in '0123456789abcdefABCDEF'
            ):
                end += 1
            out.append(chr(int(value[index + 1 : end], 16)))
            index = end
            continue

        out.append(_LUA_ESCAPES.get(escape, escape))
        index += 1

    return ''.join(out)


def _iter_lua_table_entries(text: str) -> Iterator[tuple[str, str]]:
    """Yields (key, body) for every top-level `["key"] = { ... }` entry of the
    table a module returns.

    Only the top level is walked, so nested tables (if any data field ever
    grows one) are returned as part of their parent's body rather than as
    entries of their own. String literals and `--` comments are skipped so
    braces inside them can't throw the depth counting off.
    """
    try:
        table_start = text.index('return {') + len('return')
    except ValueError:
        return

    entry_pattern = re.compile(r'\[\s*"?([\w.\- ]+)"?\s*\]\s*=\s*\{')
    index = table_start
    depth = 0
    key: str | None = None
    body_start = 0

    while index < len(text):
        char = text[index]

        if char == '-' and text.startswith('--', index):
            newline = text.find('\n', index)
            if newline == -1:
                return
            index = newline
            continue

        if char in '"\'':  # string literal
            quote_char = char
            index += 1
            while index < len(text):
                if text[index] == '\\':
                    index += 2
                    continue
                if text[index] == quote_char:
                    index += 1
                    break
                index += 1
            continue

        if char == '[' and depth == 1 and key is None:
            match = entry_pattern.match(text, index)
            if match is not None:
                key = match.group(1)
                # The entry's opening brace is consumed by the match, so depth
                # stays at 1 (inside the returned table) until its closer.
                body_start = match.end()
                index = match.end()
                continue

        if char == '{':
            depth += 1
        elif char == '}':
            depth -= 1
            if depth == 0:
                if key is None:  # end of the returned table
                    return
                yield key, text[body_start:index]
                key = None
                depth = 1

        index += 1


def _ids_from_lua_table(text: str, field: str) -> dict[str, int]:
    """Extracts {internalName: id} from a Lua data table whose entries are
    keyed by id, picking `field` (e.g. "internalName") out of each entry."""
    field_pattern = re.compile(r'\[\s*"' + re.escape(field) + r'"\s*\]\s*=\s*"((?:[^"\\]|\\.)*)"')

    ids: dict[str, int] = {}
    for key, body in _iter_lua_table_entries(text):
        if not key.lstrip('-').isdigit():
            continue
        match = field_pattern.search(body)
        if match is None:
            continue

        internal_name = _unescape_lua_string(match.group(1))
        if not internal_name:
            continue
        # A duplicated internal name means a lower id; keep the first one seen.
        ids.setdefault(internal_name, int(key))

    return ids


class _BuffCell(NamedTuple):
    """A table cell of the "Buff IDs" page: its text, and whether it was
    wrapped in <code> - which the page only does for internal names."""

    text: str
    is_code: bool


class _BuffIdsTableParser(HTMLParser):
    """Collects the rows of the "Buff IDs" page's table, as lists of cells."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[list[_BuffCell]] = []
        self._row: list[_BuffCell] | None = None
        self._text: list[str] | None = None
        self._is_code = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == 'tr':
            self._row = []
        elif tag in ('td', 'th'):
            self._text = []
            self._is_code = False
        elif tag == 'code' and self._text is not None:
            self._is_code = True

    def handle_endtag(self, tag: str) -> None:
        if tag in ('td', 'th') and self._text is not None:
            if self._row is not None:
                self._row.append(_BuffCell(''.join(self._text).strip(), self._is_code))
            self._text = None
        elif tag == 'tr' and self._row is not None:
            self.rows.append(self._row)
            self._row = None

    def handle_data(self, data: str) -> None:
        if self._text is not None:
            self._text.append(data)


def _ids_from_buff_ids_page(html: str) -> dict[str, int]:
    """Extracts {internalName: id} from the rendered "Buff IDs" page.

    Unlike items and projectiles, buffs aren't stored in a wiki data module -
    the page renders them with DPL into a table of ID / image / name / internal
    name / type, so that table is the id source. Cells are recognized by what
    they are rather than by position, so the table gaining a column wouldn't
    silently shift every id: the internal name is the row's one <code> cell,
    and the id the first cell that's all digits (which the header row, and any
    row with no internal name, don't have).
    """
    parser = _BuffIdsTableParser()
    parser.feed(html)

    ids: dict[str, int] = {}
    for row in parser.rows:
        internal_names = [cell for cell in row if cell.is_code]
        numeric = [cell for cell in row if cell.text.isdigit()]
        if len(internal_names) != 1 or not numeric:
            continue
        internal_name = internal_names[0].text
        if internal_name:
            ids.setdefault(internal_name, int(numeric[0].text))

    return ids


# --------------------------------------------------------------------------- #
# Names: the combined per-language dumps
# --------------------------------------------------------------------------- #


def _fetch_language_dump(language: str) -> dict[str, dict[str, str]]:
    """Downloads Module:GameText/db-<language>.json, keeping only CATEGORIES."""
    title = f'Module:GameText/db-{language}.json'
    body = fetch(_wiki_page_url(title))

    try:
        raw = json.loads(body)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f'{title} is not valid JSON: {exc}') from exc

    if not isinstance(raw, dict):
        raise RuntimeError(f'{title} is not a JSON object')

    kept: dict[str, dict[str, str]] = {}
    for category in CATEGORIES:
        values = raw.get(category)
        if not isinstance(values, dict):
            continue
        kept[category] = {
            internal_name: text
            for internal_name, text in sorted(values.items())
            if isinstance(internal_name, str) and isinstance(text, str) and text
        }

    missing = [category for category in CATEGORIES if category not in kept]
    if missing:
        print(f'Warning: {title} has no {", ".join(missing)}', file=sys.stderr)

    return kept


# --------------------------------------------------------------------------- #
# Putting the minimized file together
# --------------------------------------------------------------------------- #


def _entity_ids() -> dict[str, dict[str, int]]:
    """Fetches the wiki's id tables, keyed by EntityConfig name.

    Item ids come from Module:Iteminfo/luadata (the generated form of the item
    database), projectile ids from Module:Projectileinfo/data, and buff ids
    from the "Buff IDs" page. They're language independent, so all three are
    fetched exactly once per run.
    """
    sources: tuple[tuple[str, str, Callable[[str], dict[str, int]]], ...] = (
        (
            'item',
            _wiki_page_url('Module:Iteminfo/luadata'),
            lambda text: _ids_from_lua_table(text, 'internalName'),
        ),
        (
            'projectile',
            _wiki_page_url('Module:Projectileinfo/data'),
            lambda text: _ids_from_lua_table(text, 'internalName'),
        ),
        ('buff', _wiki_page_url('Buff IDs', raw=False), _ids_from_buff_ids_page),
    )

    entity_ids: dict[str, dict[str, int]] = {}
    for name, url, parse in sources:
        print(f'Fetching {name} ids from {url} ...')
        ids = parse(fetch(url))
        if not ids:
            raise RuntimeError(f'No {name} ids parsed from {url}')
        print(f'  {len(ids)} {name} ids')
        entity_ids[name] = ids
        time.sleep(REQUEST_DELAY)

    return entity_ids


def _named_objects(name_dumps: dict[str, dict[str, dict[str, str]]]) -> set[str]:
    """Every internal name any of the fetched languages has a name for.

    Names are the entries' identity, so this is what the id tables get pruned
    to: an id no language can name (placeholder ids, deprecated entries, ...)
    would only bloat every file. Names are collected across *all* languages so
    every dump ends up with the same id tables - a language is free to name a
    different subset than its siblings, but ids are a language independent
    fact and shouldn't disagree between files.
    """
    return {
        internal_name
        for categories in name_dumps.values()
        for names in categories.values()
        for internal_name in names
    }


def build_dump(
    categories: dict[str, dict[str, str]],
    entity_ids: dict[str, dict[str, int]],
    named: set[str],
) -> dict:
    """Assembles one language's dump: its kept categories plus the shared,
    pruned id tables."""
    ids = {
        name: {
            internal_name: entry_id
            for internal_name, entry_id in sorted(table.items())
            if internal_name in named
        }
        for name, table in entity_ids.items()
    }
    return {**categories, IDS_KEY: ids}


def write_dump(dump: dict, path: Path) -> None:
    """Writes a dump compactly and deterministically: sorted keys, no
    indentation, UTF-8 (so non-latin languages stay readable), trailing
    newline."""
    ordered = {
        key: (
            {internal_name: ids for internal_name, ids in sorted(dump[IDS_KEY].items())}
            if key == IDS_KEY
            else dump[key]
        )
        for key in sorted(dump)
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(ordered, ensure_ascii=False, separators=(',', ':')) + '\n',
        encoding='utf-8',
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Fetch the terraria wiki's combined localization dumps and write the "
            'minimized per-language files the package reads.'
        )
    )
    parser.add_argument(
        '-l',
        '--language',
        action='append',
        dest='languages',
        metavar='CODE',
        help=(f'wiki language code to dump, repeatable (default: {", ".join(DEFAULT_LANGUAGES)})'),
    )
    parser.add_argument(
        '-o',
        '--output-dir',
        type=Path,
        default=Path(__file__).resolve().parent.parent / 'terrariamuzz' / 'localization',
        help='directory the db-<language>.json files are written to',
    )
    parser.add_argument(
        '-n',
        '--dry-run',
        action='store_true',
        help='report what each file would contain without writing anything',
    )
    args = parser.parse_args(argv)

    languages = tuple(args.languages or DEFAULT_LANGUAGES)
    entity_ids = _entity_ids()

    name_dumps: dict[str, dict[str, dict[str, str]]] = {}
    for language in languages:
        print(f'Fetching {language} names from Module:GameText/db-{language}.json ...')
        name_dumps[language] = _fetch_language_dump(language)
        time.sleep(REQUEST_DELAY)

    named = _named_objects(name_dumps)

    for language, categories in name_dumps.items():
        dump = build_dump(categories, entity_ids, named)
        path = args.output_dir / f'db-{language}.json'

        if args.dry_run:
            print(f'[dry run] {path}')
        else:
            write_dump(dump, path)

        for category in sorted(categories):
            print(f'  {category}: {len(categories[category])} names')
        print(
            '  ids: '
            + ', '.join(f'{name} {len(table)}' for name, table in sorted(dump[IDS_KEY].items()))
            + f' ({len(named)} named objects)'
        )
        if not args.dry_run:
            print(f'Wrote {path} ({path.stat().st_size:,} bytes)')

    return 0


if __name__ == '__main__':
    raise SystemExit(main())
