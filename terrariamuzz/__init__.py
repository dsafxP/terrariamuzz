"""Intermediary between Terraria localization data, wiki id/internal-name dumps, and fuzzy matching libraries."""

from terrariamuzz.config import ITEM_CONFIG, PROJECTILE_CONFIG, EntityConfig
from terrariamuzz.loader import (
    clear_cache,
    extract_locale_from_filename,
    get_items,
    get_projectiles,
)
from terrariamuzz.models import GameObjectEntry

__version__ = '0.1.0.1456'

__all__ = [
    'GameObjectEntry',
    'EntityConfig',
    'ITEM_CONFIG',
    'PROJECTILE_CONFIG',
    'get_items',
    'get_projectiles',
    'clear_cache',
    'extract_locale_from_filename',
]
