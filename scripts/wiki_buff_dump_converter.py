#!/usr/bin/env python3
"""
wiki_buff_dump_converter.py

Standalone helper script that converts the terraria wiki's "GetBuffInfo" database dump (a page of DPL
#dplvar:set wikitext, not JSON) into a JSON file shaped like the project's
other id-keyed dumps (see Projectileinfo.data.json).

The wiki dump looks like this (one line per field, per buff id):

    1-->|__buff:image:1|Obsidian Skin.png<!--
    1-->|__buff:iname:1|ObsidianSkin<!--
    1-->|__buff:ename:1|Obsidian Skin<!--
    1-->|__buff:type:1|buff<!--

i.e. each line is: "<id>-->|__buff:<field>:<id>|<value><!--", repeated for
every field of every buff id, plus a couple of header/count lines that
don't follow that shape and are ignored.

Usage:
    python wiki_buff_dump_converter.py <input_file>

Output:
    Always written as "GetBuffInfo.json" in the current working directory.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

# Matches one "<id>-->|__buff:<field>:<id>|<value><!--" line. The id is
# captured once; the wiki dump repeats it before and after the field name,
# but both copies are always identical, so the second copy is only matched
# (not re-captured) via a backreference for extra safety.
_BUFF_LINE_PATTERN = re.compile(
    r"""^\s*
    (?P<id>\d+)-->\|__buff:
    (?P<field>[A-Za-z0-9_]+):
    (?P=id)\|
    (?P<value>.*?)
    (?:<!--)?\s*$
    """,
    re.VERBOSE,
)


def parse_buff_dump(text: str) -> dict[str, dict[str, str]]:
    """Parses the raw wiki dump text into {id: {field: value}}.

    The buff's numeric index in the wiki dump *is* its id, so it's used
    directly as the top-level key - mirroring how Projectileinfo.data.json
    keys its per-id objects. Lines that don't match the expected
    "<id>-->|__buff:<field>:<id>|<value>" shape (headers, the total
    "__buff:count" line, blank lines, stray comments, etc.) are skipped
    rather than raising, so a partially malformed/edited dump still yields
    whatever could be parsed.
    """
    buffs: dict[str, dict[str, str]] = {}

    for raw_line in text.splitlines():
        match = _BUFF_LINE_PATTERN.match(raw_line)
        if match is None:
            continue

        buff_id = match.group('id')
        field = match.group('field')
        value = match.group('value')

        buffs.setdefault(buff_id, {})[field] = value

    return buffs


def convert(input_path: Path, output_path: Path) -> int:
    """Reads input_path, converts it, writes output_path. Returns the
    number of buff ids written."""
    text = input_path.read_text(encoding='utf-8')
    buffs = parse_buff_dump(text)

    # Sort numerically by id for a stable, human-readable output file.
    ordered = {str(buff_id): buffs[str(buff_id)] for buff_id in sorted(map(int, buffs))}

    output_path.write_text(
        json.dumps(ordered, indent=2, ensure_ascii=False) + '\n',
        encoding='utf-8',
    )
    return len(ordered)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            'Convert a terraria wiki GetBuffInfo dump (DPL wikitext) into '
            'a project-usable GetBuffInfo.json file.'
        )
    )
    parser.add_argument('input_file', help='Path to the wiki buff dump text file')
    args = parser.parse_args(argv)

    input_path = Path(args.input_file)
    if not input_path.is_file():
        print(f'Input file not found: {input_path}', file=sys.stderr)
        return 1

    output_path = Path('GetBuffInfo.json')

    try:
        count = convert(input_path, output_path)
    except OSError as exc:
        print(f'Failed to read/write files: {exc}', file=sys.stderr)
        return 1

    if count == 0:
        print(
            'Warning: no buff entries were parsed - check that the input '
            'file matches the expected wiki dump format.',
            file=sys.stderr,
        )

    print(f'Wrote {count} buffs to {output_path}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
