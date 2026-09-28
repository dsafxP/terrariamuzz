"""Intermediary between Terraria localization data, wiki id/internal-name dumps, and fuzzy matching libraries."""

from terrariamuzz.config import BUFF_CONFIG, ITEM_CONFIG, PROJECTILE_CONFIG, EntityConfig
from terrariamuzz.loader import (
    clear_cache,
    extract_language_from_filename,
    get_buffs,
    get_items,
    get_languages,
    get_projectiles,
)
from terrariamuzz.models import GameObjectEntry

__version__ = '0.1.0.1458'

__all__ = [
    'GameObjectEntry',
    'EntityConfig',
    'ITEM_CONFIG',
    'PROJECTILE_CONFIG',
    'BUFF_CONFIG',
    'get_items',
    'get_projectiles',
    'get_buffs',
    'get_languages',
    'clear_cache',
    'extract_language_from_filename',
]
