"""Comments and attached files for farmOS logs and assets.

farmOS keeps these outside the log/asset resource itself:

* Files and images are separate ``file--file`` entities referenced through the
  ``file`` and ``image`` relationships. They are fetched through the JSON:API
  related-resource route, e.g. ``/api/log/lab_test/{uuid}/file``.
* Comments are ``comment--*`` entities that point back at the log or asset
  through ``entity_id``. The comment bundle names are discovered from the
  ``/api`` root links so this works whatever the bundles are called.
"""

import json
import logging
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from farmos_client import get_client

# Relationships on logs/assets that point at file--file entities
_FILE_FIELDS = ("file", "image")

_comment_bundles_cache: Optional[list[str]] = None

DOWNLOAD_DIR = Path(
    os.environ.get("FARMOS_DOWNLOAD_DIR")
    or Path(__file__).resolve().parent.parent / "downloads"
)


def _ts_to_iso(ts) -> Optional[str]:
    if ts is None:
        return None
    try:
        return datetime.fromtimestamp(int(ts), tz=timezone.utc).isoformat()
    except (ValueError, TypeError):
        return str(ts)


def _short_error(e: Exception) -> str:
    """Keep error messages readable: drop HTML error pages, cap the length."""
    msg = str(e)
    if "<!DOCTYPE" in msg or "<html" in msg:
        msg = msg.split(":", 1)[0] + " (HTML error page)"
    return msg[:200]


def _text(field) -> Optional[str]:
    if field is None:
        return None
    if isinstance(field, dict):
        return field.get("value")
    return str(field)


# ---------------------------------------------------------------------------
# Files
# ---------------------------------------------------------------------------

def _normalize_file(resource: dict, field: str) -> dict:
    attrs = resource.get("attributes", {})
    uri = attrs.get("uri") or {}
    return {
        "id": resource.get("id"),
        "field": field,
        "filename": attrs.get("filename"),
        "mime": attrs.get("filemime"),
        "size": attrs.get("filesize"),
        "created": _ts_to_iso(attrs.get("created")),
        "url": uri.get("url") if isinstance(uri, dict) else None,
    }


def fetch_files(client, entity_type: str, bundle: str, uuid: str) -> tuple[list[dict], list[str]]:
    """Return (files, warnings) for a log or asset."""
    files: list[dict] = []
    warnings: list[str] = []
    for field in _FILE_FIELDS:
        try:
            result = client.get(f"{entity_type}/{bundle}/{uuid}/{field}")
        except Exception as e:
            warnings.append(f"{field}: {_short_error(e)}")
            continue
        data = result.get("data") or []
        if isinstance(data, dict):
            data = [data]
        files.extend(_normalize_file(r, field) for r in data if isinstance(r, dict))
    return files, warnings


# ---------------------------------------------------------------------------
# Comments
# ---------------------------------------------------------------------------

def _comment_bundles(client) -> list[str]:
    """Comment bundles exposed by this farmOS API, from the /api root links."""
    global _comment_bundles_cache
    if _comment_bundles_cache is None:
        try:
            links = client.get_root().get("links", {})
            _comment_bundles_cache = sorted(
                k.split("--", 1)[1] for k in links if k.startswith("comment--")
            )
        except Exception as e:
            logging.warning("COMMENTS could not read /api root links: %s", e)
            return []  # do not cache a failure
    return _comment_bundles_cache


def _normalize_comment(resource: dict, included: dict) -> dict:
    attrs = resource.get("attributes", {})
    rels = resource.get("relationships", {})
    author = None
    uid = (rels.get("uid") or {}).get("data")
    if isinstance(uid, dict) and uid.get("id"):
        inc = included.get(uid["id"], {}).get("attributes", {})
        author = inc.get("display_name") or inc.get("name") or uid["id"]
    return {
        "id": resource.get("id"),
        "created": _ts_to_iso(attrs.get("created")),
        "changed": _ts_to_iso(attrs.get("changed")),
        "author": author,
        "subject": attrs.get("subject"),
        "text": _text(attrs.get("comment_body")),
    }


def fetch_comments(client, entity_type: str, uuid: str) -> tuple[list[dict], list[str]]:
    """Return (comments, warnings) for a log or asset, oldest first."""
    comments: list[dict] = []
    warnings: list[str] = []
    bundles = _comment_bundles(client)
    if not bundles:
        return comments, ["this farmOS API lists no comment resources (comment--*), "
                          "so comments cannot be read through JSON:API"]
    for bundle in bundles:
        base = {"filter[entity_id.id]": uuid, "sort": "created"}
        result = None
        for params in ({**base, "include": "uid"}, base):
            try:
                result = client.get(f"comment/{bundle}", params=params)
                break
            except Exception as e:
                last_error = e
        if result is None:
            warnings.append(f"comment/{bundle}: {_short_error(last_error)}")
            continue
        included = {r["id"]: r for r in result.get("included", []) if isinstance(r, dict)}
        for r in result.get("data", []):
            if r.get("attributes", {}).get("entity_type") not in (None, entity_type):
                continue
            comments.append(_normalize_comment(r, included))
    comments.sort(key=lambda c: c.get("created") or "")
    return comments, warnings


def _comment_field_info(attributes: Optional[dict]) -> Optional[dict]:
    """Read the host entity's comment field (status and comment_count), if any."""
    for name, value in (attributes or {}).items():
        if isinstance(value, dict) and "comment_count" in value:
            return {"field": name, "comment_count": value.get("comment_count"),
                    "last_comment": _ts_to_iso(value.get("last_comment_timestamp"))}
    return None


def add_extras(client, normalized: dict, entity_type: str, bundle: str, uuid: str,
               attributes: Optional[dict] = None) -> dict:
    """Attach 'comments' and 'files' to a normalised log or asset dict in place.

    attributes: the raw JSON:API attributes of the log/asset. If its comment
    field is exposed, 'comment_count' is added so missing comments are noticed.
    """
    comments, c_warn = fetch_comments(client, entity_type, uuid)
    files, f_warn = fetch_files(client, entity_type, bundle, uuid)
    normalized["comments"] = comments
    normalized["files"] = files
    info = _comment_field_info(attributes)
    if info:
        normalized["comment_count"] = info["comment_count"]
        if info["comment_count"] and not comments:
            c_warn.append(f"farmOS reports {info['comment_count']} comment(s) "
                          f"(field '{info['field']}') that could not be read")
    if c_warn or f_warn:
        normalized["_attachment_warnings"] = c_warn + f_warn
    return normalized


# ---------------------------------------------------------------------------
# Tool: download a file
# ---------------------------------------------------------------------------

def _safe_name(name: str) -> str:
    name = re.sub(r"[^\w.\- ]+", "_", name, flags=re.UNICODE).strip(" .")
    return name or "file"


def download_file(file_id: str) -> str:
    """Download a file attached to a farmOS log or asset and save it locally.

    Use the file 'id' listed under 'files' in get_log or get_asset. The file is
    saved in the server's downloads folder (FARMOS_DOWNLOAD_DIR, default
    ./downloads next to server.py), where it can be opened or read. For PDFs the
    text is also returned when the optional 'pypdf' package is installed.

    Args:
        file_id: UUID of the file--file entity.

    Returns:
        JSON with the local path, filename, MIME type and size (and 'text' for
        PDFs when available).
    """
    try:
        client = get_client()
        meta = client.get(f"file/file/{file_id}").get("data", {})
        info = _normalize_file(meta, "file")
        url = info.get("url")
        if not url:
            return json.dumps({"error": f"File {file_id} has no download URL", "file": info})
        if url.startswith("/"):
            url = client.base_url + url

        content = client.download(url)

        DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
        path = DOWNLOAD_DIR / f"{file_id[:8]}-{_safe_name(info.get('filename') or 'file')}"
        path.write_bytes(content)

        out = {
            "path": str(path),
            "filename": info.get("filename"),
            "mime": info.get("mime"),
            "bytes": len(content),
        }

        if (info.get("mime") or "").endswith("pdf") or path.suffix.lower() == ".pdf":
            try:
                from pypdf import PdfReader  # optional dependency
                reader = PdfReader(str(path))
                out["pages"] = len(reader.pages)
                out["text"] = "\n\n".join(
                    f"--- page {i + 1} ---\n{p.extract_text() or ''}" for i, p in enumerate(reader.pages)
                )
            except ImportError:
                out["text_note"] = "Install 'pypdf' to get PDF text in this response."
            except Exception as e:
                out["text_note"] = f"Could not extract PDF text: {e}"

        return json.dumps(out, indent=2)

    except Exception as e:
        return json.dumps({"error": str(e)})
