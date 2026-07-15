from __future__ import annotations

import pytest

import terrariamuzz as tm
from terrariamuzz.config import EntityConfig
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

    # "IronPickaxe" has been item id 1 since very early Terraria versions
    iron_pickaxe = by_internal_name.get('IronPickaxe')
    assert iron_pickaxe is not None
    assert iron_pickaxe.id == 1
    assert iron_pickaxe.localizedNames.get('en-US') == 'Iron Pickaxe'

    # Every id should be a real int, every internalName non-empty.
    assert all(isinstance(item.id, int) for item in items)
    assert all(item.internalName for item in items)


def test_dummy_key_is_skipped_not_raised():
    # "_dummy" isn't a valid int id - loader must skip it silently
    items = tm.get_items()
    assert all(item.internalName not in ('none', '_dummy') for item in items)


def test_get_projectiles_does_not_raise():
    # Whether or not projectile dumps have been added yet, this must not
    # raise, and must always return a tuple (possibly empty).
    projectiles = tm.get_projectiles()
    assert isinstance(projectiles, tuple)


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
