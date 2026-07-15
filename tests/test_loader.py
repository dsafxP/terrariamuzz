from __future__ import annotations

import pytest

import terrariamuzz as tm
from terrariamuzz.config import BUFF_CONFIG, ITEM_CONFIG, PROJECTILE_CONFIG, EntityConfig
from terrariamuzz import loader


@pytest.fixture(autouse=True)
def _clear_cache():
    tm.clear_cache()
    yield
    tm.clear_cache()


def test_get_items_loads_real_data():
    # Sanity check against the full dump rather than an exact set - the real
    # data has thousands of entries and changes across game updates.
    items = tm.get_items()
    assert len(items) > 1000

    by_internal_name = {item.internalName: item for item in items}

    # "IronPickaxe" has been item id 1 since very early Terraria versions -
    # a stable spot check that both mappings (dump + localization) worked.
    iron_pickaxe = by_internal_name.get('IronPickaxe')
    assert iron_pickaxe is not None
    assert iron_pickaxe.id == 1
    assert iron_pickaxe.localizedNames.get('en-US') == 'Iron Pickaxe'

    # Every id should be a real int, every internalName non-empty.
    assert all(isinstance(item.id, int) for item in items)
    assert all(item.internalName for item in items)


def test_dummy_key_is_skipped_not_raised():
    # "_dummy" isn't a valid int id - loader must skip it silently, no
    # matter how large the real dump is.
    items = tm.get_items()
    assert all(item.internalName not in ('none', '_dummy') for item in items)


def test_get_projectiles_loads_real_data():
    # Same shape of sanity check as items: don't assert an exact set, just
    # that a large number of entries loaded and a stable one looks right.
    projectiles = tm.get_projectiles()
    assert len(projectiles) > 100

    by_internal_name = {p.internalName: p for p in projectiles}

    chainsaw = by_internal_name.get('AdamantiteChainsaw')
    assert chainsaw is not None
    assert chainsaw.localizedNames.get('en-US') == 'Adamantite Chainsaw'

    assert all(isinstance(p.id, int) for p in projectiles)
    assert all(p.internalName for p in projectiles)


def test_projectile_none_placeholder_is_skipped():
    # The projectile dump's id "0" has internalName "None" - a sentinel for
    # "no projectile", not a real entry. Must be filtered like the item
    # dump's "_dummy" key is.
    projectiles = tm.get_projectiles()
    assert all(p.internalName != 'None' for p in projectiles)
    assert all(p.id != 0 for p in projectiles)


def test_id_keyed_objects_parser_skips_invalid_entries():
    # Pure unit test against the projectile-shaped parser directly, so it
    # doesn't depend on the size/content of the real dump.
    dump = {
        '0': {'internalName': 'None'},  # placeholder sentinel
        '1': {'internalName': 'Valid'},
        'abc': {'internalName': 'BadId'},  # non-numeric id
        '2': {'noInternalNameField': True},  # missing internalName
        '3': 'not a dict',  # malformed entry
    }
    entries = loader._entries_from_id_keyed_objects(PROJECTILE_CONFIG, dump)
    assert set(entries) == {'Valid'}
    assert entries['Valid'].id == 1


def test_id_to_internal_name_map_parser_skips_invalid_entries():
    # Same idea for the item-shaped parser.
    dump = {
        'itemInternalNameFromId': {
            '_dummy': 'none',  # non-numeric id
            '1': 'Valid',
            '2': '',  # empty internalName
        }
    }
    entries = loader._entries_from_id_to_internal_name_map(ITEM_CONFIG, dump)
    assert set(entries) == {'Valid'}


def test_get_buffs_loads_real_data():
    # Same shape of sanity check as items/projectiles - don't assert an
    # exact set, just that a large number of entries loaded and a stable
    # one looks right.
    buffs = tm.get_buffs()
    assert len(buffs) > 50

    by_internal_name = {b.internalName: b for b in buffs}

    regeneration = by_internal_name.get('Regeneration')
    assert regeneration is not None
    assert regeneration.localizedNames.get('en-US') == 'Regeneration'

    assert all(isinstance(b.id, int) for b in buffs)
    assert all(b.internalName for b in buffs)


def test_buff_parser_reads_iname_field():
    # Buffs use "iname" rather than "internalName" as their dump field -
    # confirm the id_keyed_objects parser honors dump_internal_name_field
    # per config rather than hardcoding a field name.
    dump = {
        '1': {'iname': 'ObsidianSkin', 'ename': 'Obsidian Skin', 'type': 'buff'},
        '2': {'ename': 'Missing Iname'},  # no "iname" field -> skipped
    }
    entries = loader._entries_from_id_keyed_objects(BUFF_CONFIG, dump)
    assert set(entries) == {'ObsidianSkin'}
    assert entries['ObsidianSkin'].id == 1


def test_extract_locale_from_filename():
    assert (
        tm.extract_locale_from_filename('Terraria.Localization.Content.en-US.Items.json') == 'en-US'
    )
    assert (
        tm.extract_locale_from_filename('Terraria.Localization.Content.pt-BR.Projectiles.json')
        == 'pt-BR'
    )
    assert tm.extract_locale_from_filename('garbage.json') is None
    assert tm.extract_locale_from_filename('') is None


def test_missing_data_dump_returns_empty_not_raises(tmp_path, monkeypatch):
    monkeypatch.setattr(loader, 'DATA_DIR', tmp_path)
    monkeypatch.setattr(loader, 'TERRARIA_DIR', tmp_path)
    tm.clear_cache()
    assert tm.get_items() == ()
    assert tm.get_projectiles() == ()
    assert tm.get_buffs() == ()


def test_malformed_json_returns_none_not_raises(tmp_path):
    bad_file = tmp_path / 'broken.json'
    bad_file.write_text('{not valid json')
    assert loader._load_json_object(bad_file) is None


def test_non_object_json_returns_none(tmp_path):
    list_file = tmp_path / 'list.json'
    list_file.write_text('[1, 2, 3]')
    assert loader._load_json_object(list_file) is None


def test_missing_file_returns_none(tmp_path):
    assert loader._load_json_object(tmp_path / 'does_not_exist.json') is None


def test_entity_config_is_hashable_and_frozen():
    cfg = EntityConfig(
        name='item',
        data_dump_filename='x.json',
        id_key='k',
        localization_glob='*.json',
        localization_top_key='ItemName',
    )
    with pytest.raises(AttributeError):
        cfg.name = 'other'  # type: ignore[misc]
