"""Discover which bundles this farmOS instance actually has.

The /api root document lists every JSON:API resource type, e.g. 'log--input'
or 'asset--bee_colony'. Reading it means custom types from contributed
modules are found and types that are not installed are not queried.
"""

import logging

_cache: dict[str, list[str]] = {}


def bundles(client, entity_type: str, fallback: list[str]) -> list[str]:
    """Bundles of an entity type ('log', 'asset', ...) exposed by the API.

    Falls back to the given list if the root document cannot be read.
    """
    if entity_type in _cache:
        return _cache[entity_type]
    try:
        links = client.get_root().get("links", {})
    except Exception as e:
        logging.warning("DISCOVERY could not read /api root links: %s", e)
        return list(fallback)
    prefix = f"{entity_type}--"
    found = sorted(k[len(prefix):] for k in links if k.startswith(prefix))
    if not found:
        return list(fallback)
    _cache[entity_type] = found
    return found
