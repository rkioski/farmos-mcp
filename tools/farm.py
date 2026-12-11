import json

from farmos_client import get_client


def get_farm_info() -> str:
    """Get information about the farmOS instance.

    Returns the farm name, URL, farmOS version, system of measurement, the
    UUID of the currently authenticated user, and the resource types the API
    exposes (e.g. 'log--input', 'asset--land'). Useful for orientation and
    for confirming which farm and user account the server is connected to.

    Returns:
        JSON with farm metadata from the JSON:API root document.
    """
    try:
        client = get_client()
        # The JSON:API root document (/api) carries farmOS metadata in
        # meta.farm (name, url, version, system_of_measurement) and the
        # authenticated user in meta.links.me.
        root = client.get_root()
        meta = root.get("meta", {})
        farm = meta.get("farm") or {}

        info: dict = {
            key: farm[key]
            for key in ("name", "url", "version", "system_of_measurement")
            if key in farm
        }
        me = (meta.get("links") or {}).get("me") or {}
        user_id = (me.get("meta") or {}).get("id")
        if user_id:
            info["user_id"] = user_id

        # Resource types this API exposes, e.g. 'log--input', 'comment--log'.
        # Shows which log/asset types and optional modules are available.
        types = sorted(k for k in (root.get("links") or {}) if "--" in k)
        if types:
            info["resource_types"] = types

        if not info:
            # Unexpected response shape — return raw meta for inspection
            info = {"raw_meta": meta}

        return json.dumps(info, indent=2)

    except Exception as e:
        return json.dumps({"error": str(e)})
