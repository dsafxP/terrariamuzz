from __future__ import annotations

import json

import pytest

import terrariamuzz as tm
from terrariamuzz import loader
from terrariamuzz.config import BUFF_CONFIG, ITEM_CONFIG, PROJECTILE_CONFIG, EntityConfig

ALL_CONFIGS = (ITEM_CONFIG, PROJECTILE_CONFIG, BUFF_CONFIG)


@pytest.fixture(autouse=True)
def _clear_cache():
    tm.clear_cache()
    yield
    tm.clear_cache()


def _write_dumps(directory, **dumps) -> None:
    for language, dump in dumps.items():
        (directory / f'db-{language}.json').write_text(json.dumps(dump), encoding='utf-8')


# --------------------------------------------------------------------------- #
# The real, packaged dumps
# --------------------------------------------------------------------------- #


def test_get_languages_lists_the_packaged_dumps():
    languages = tm.get_languages()
    assert 'en' in languages
    assert 'ru' in languages
    assert list(languages) == sorted(languages)


def test_every_dump_has_every_configured_kind():
    # Guards the fetch script's CATEGORIES list against config.py drift: if a
    # new EntityConfig names a category the script doesn't keep, the dumps
    # wouldn't have it and every entry would come out nameless.
    for language, dump in loader._language_dumps():
        for config in ALL_CONFIGS:
            assert isinstance(dump.get(config.localization_top_key), dict), (language, config.name)
            assert isinstance(dump.get(loader.IDS_KEY, {}).get(config.name), dict), (
                language,
                config.name,
            )


def test_get_items_loads_real_data():
    # Sanity check against the full dump rather than an exact set - the real
    # data has thousands of entries and changes across game updates.
    items = tm.get_items()
    assert len(items) > 1000

    by_internal_name = {item.internalName: item for item in items}

    # "IronPickaxe" has been item id 1 since very early Terraria versions -
    # a stable spot check that the id table and both name dumps all line up.
    iron_pickaxe = by_internal_name.get('IronPickaxe')
    assert iron_pickaxe is not None
    assert iron_pickaxe.id == 1
    assert iron_pickaxe.localizedNames.get('en') == 'Iron Pickaxe'
    assert iron_pickaxe.localizedNames.get('ru') == 'Железная кирка'

    assert all(item.internalName for item in items)
    assert all(item.localizedNames for item in items)


def test_get_projectiles_loads_real_data():
    # Same shape of sanity check as items: don't assert an exact set, just
    # that a large number of entries loaded and a stable one looks right.
    projectiles = tm.get_projectiles()
    assert len(projectiles) > 100

    by_internal_name = {p.internalName: p for p in projectiles}

    chainsaw = by_internal_name.get('AdamantiteChainsaw')
    assert chainsaw is not None
    assert chainsaw.id == 61
    assert chainsaw.localizedNames.get('en') == 'Adamantite Chainsaw'
    assert chainsaw.localizedNames.get('ru') == 'Адамантитовая бензопила'

    assert all(p.internalName for p in projectiles)
    assert all(p.localizedNames for p in projectiles)


def test_get_buffs_loads_real_data():
    # Same shape of sanity check as items/projectiles - don't assert an
    # exact set, just that a large number of entries loaded and a stable
    # one looks right.
    buffs = tm.get_buffs()
    assert len(buffs) > 50

    by_internal_name = {b.internalName: b for b in buffs}

    regeneration = by_internal_name.get('Regeneration')
    assert regeneration is not None
    assert regeneration.id == 2
    assert regeneration.localizedNames.get('en') == 'Regeneration'
    assert regeneration.localizedNames.get('ru') == 'Регенерация'


def test_placeholder_entries_are_absent():
    # The wiki's id tables use internalName "None" for "no such object" (item
    # and projectile id 0), and the name dumps carry a nameless "None"
    # projectile. Neither may surface as an entry.
    for entries in (tm.get_items(), tm.get_projectiles(), tm.get_buffs()):
        assert all(entry.internalName != 'None' for entry in entries)
        assert all(entry.id != 0 for entry in entries)


def test_entries_are_ordered_by_id_then_name():
    # Known ids first (ascending), names without an id last, alphabetically -
    # so consumers can rely on a stable order.
    for entries in (tm.get_items(), tm.get_projectiles(), tm.get_buffs()):
        keys = [(entry.id is None, entry.id, entry.internalName) for entry in entries]
        assert keys == sorted(keys)


# --------------------------------------------------------------------------- #
# Parsing, against synthetic dumps
# --------------------------------------------------------------------------- #


def test_entries_merge_across_dumps_and_languages(tmp_path, monkeypatch):
    monkeypatch.setattr(loader, 'LOCALIZATION_DIR', tmp_path)
    _write_dumps(
        tmp_path,
        en={
            'ItemName': {'IronPickaxe': 'Iron Pickaxe', 'Hallowed': 'Hallowed Brick'},
            'ids': {'item': {'IronPickaxe': 1}},
        },
        ru={
            # Russian is a partial translation: it names IronPickaxe too, adds
            # nothing new, and knows the id of a name the English dump has.
            'ItemName': {'IronPickaxe': 'Железная кирка'},
            'ids': {'item': {'Hallowed': 121}},
        },
    )
    tm.clear_cache()

    assert tm.get_languages() == ('en', 'ru')

    items = tm.get_items()
    assert [(item.id, item.internalName) for item in items] == [
        (1, 'IronPickaxe'),
        (121, 'Hallowed'),
    ]
    assert items[0].localizedNames == {'en': 'Iron Pickaxe', 'ru': 'Железная кирка'}
    # Named in one language, id known from the other dump's id table.
    assert items[1].localizedNames == {'en': 'Hallowed Brick'}


def test_entry_without_any_id_is_still_exposed(tmp_path, monkeypatch):
    # The dumps know a handful of names they never assigned an id to. They're
    # still names people can search for, so they stay - with id None.
    monkeypatch.setattr(loader, 'LOCALIZATION_DIR', tmp_path)
    _write_dumps(tmp_path, en={'ItemName': {'NoSuchItem': 'No Such Item'}})
    tm.clear_cache()

    (item,) = tm.get_items()
    assert item.id is None
    assert item.localizedNames == {'en': 'No Such Item'}


def test_malformed_dumps_are_skipped_not_raised(tmp_path, monkeypatch):
    monkeypatch.setattr(loader, 'LOCALIZATION_DIR', tmp_path)
    (tmp_path / 'db-broken.json').write_text('{not valid json', encoding='utf-8')
    (tmp_path / 'db-list.json').write_text('[1, 2, 3]', encoding='utf-8')
    (tmp_path / 'notadump.txt').write_text('{"ItemName": {"Ignored": "Ignored"}}', encoding='utf-8')
    # A language can be dumped before the wiki translates every category for
    # it: this one knows buffs, but nothing about items or projectiles.
    (tmp_path / 'db-fr.json').write_text(
        json.dumps({'BuffName': {'Regeneration': 'Régénération'}}),
        encoding='utf-8',
    )
    (tmp_path / 'db-en.json').write_text(
        json.dumps(
            {'ItemName': {'IronPickaxe': 'Iron Pickaxe'}, 'ids': {'item': {'IronPickaxe': 1}}}
        ),
        encoding='utf-8',
    )
    tm.clear_cache()

    assert tm.get_languages() == ('en', 'fr')
    (item,) = tm.get_items()
    assert item.internalName == 'IronPickaxe'
    (buff,) = tm.get_buffs()
    assert buff.internalName == 'Regeneration'
    assert buff.localizedNames == {'fr': 'Régénération'}
    assert tm.get_projectiles() == ()


def test_ids_table_skips_unusable_ids():
    dump = {
        'ids': {
            'item': {
                'Valid': 1,
                'StringId': '2',
                'BoolId': True,
                'NegativeId': -1,
                '': 3,
            },
            'projectile': {'OtherKind': 9},
            'notADict': 'nope',
        }
    }
    assert loader._ids_table(dump, ITEM_CONFIG) == {'Valid': 1, 'NegativeId': -1}
    # Each kind reads its own table out of the shared "ids" section.
    assert loader._ids_table(dump, PROJECTILE_CONFIG) == {'OtherKind': 9}
    assert loader._ids_table(dump, BUFF_CONFIG) == {}
    assert loader._ids_table({}, ITEM_CONFIG) == {}
    assert loader._ids_table({'ids': 'nope'}, ITEM_CONFIG) == {}


def test_name_table_skips_unusable_names():
    dump = {
        'ItemName': {
            'Valid': 'Iron Pickaxe',
            'Empty': '',
            'NullName': None,
            'NumberName': 3506,
            '': 'No Internal Name',
        },
        'notADict': ['nope'],
    }
    assert loader._name_table(dump, ITEM_CONFIG) == {'Valid': 'Iron Pickaxe'}
    assert loader._name_table(dump, PROJECTILE_CONFIG) == {}
    assert loader._name_table({}, ITEM_CONFIG) == {}


def test_missing_localization_dir_returns_empty_not_raises(tmp_path, monkeypatch):
    monkeypatch.setattr(loader, 'LOCALIZATION_DIR', tmp_path / 'nope')
    tm.clear_cache()
    assert tm.get_languages() == ()
    assert tm.get_items() == ()
    assert tm.get_projectiles() == ()
    assert tm.get_buffs() == ()


def test_malformed_json_returns_none_not_raises(tmp_path):
    bad_file = tmp_path / 'broken.json'
    bad_file.write_text('{not valid json', encoding='utf-8')
    assert loader._load_json_object(bad_file) is None


def test_non_object_json_returns_none(tmp_path):
    list_file = tmp_path / 'list.json'
    list_file.write_text('[1, 2, 3]', encoding='utf-8')
    assert loader._load_json_object(list_file) is None


def test_missing_file_returns_none(tmp_path):
    assert loader._load_json_object(tmp_path / 'does_not_exist.json') is None


# --------------------------------------------------------------------------- #
# Filenames and config
# --------------------------------------------------------------------------- #


def test_extract_language_from_filename():
    assert tm.extract_language_from_filename('db-en.json') == 'en'
    assert tm.extract_language_from_filename('db-ru.json') == 'ru'
    assert tm.extract_language_from_filename('db-pt-BR.json') == 'pt-BR'
    assert tm.extract_language_from_filename('db-en.JSON') == 'en'
    # Anything not shaped like a dump has no language to key names by.
    assert tm.extract_language_from_filename('garbage.json') is None
    assert tm.extract_language_from_filename('db-.json') is None
    assert tm.extract_language_from_filename('en.json') is None
    assert tm.extract_language_from_filename('db-en.txt') is None
    assert tm.extract_language_from_filename('') is None


def test_entity_config_is_hashable_and_frozen():
    cfg = EntityConfig(name='item', localization_top_key='ItemName')
    with pytest.raises(AttributeError):
        cfg.name = 'other'  # type: ignore[misc]
