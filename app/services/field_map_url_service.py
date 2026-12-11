from __future__ import annotations

import json
import re
from urllib.parse import urlparse, urlunparse

from app.services.print_order_service import print_order_match_key


def _clean(value: object) -> str:
    return str(value or "").strip()


def normalize_field_map_viewer_url(raw: object) -> str:
    """Keep http(s) map links, and store Google My Maps edit URLs as viewer URLs."""
    text = _clean(raw)
    if not text:
        return ""
    parsed = urlparse(text)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        return ""
    path = parsed.path or ""
    host = parsed.netloc.lower()
    if host.endswith("google.com") and "/maps/d/" in path:
        path = re.sub(r"/edit/?$", "/viewer", path)
    return urlunparse(parsed._replace(path=path))


def parse_field_map_urls(raw_json: object) -> dict[str, str]:
    try:
        payload = json.loads(str(raw_json or "") or "{}")
    except json.JSONDecodeError:
        payload = {}
    items: list[tuple[str, object]] = []
    if isinstance(payload, dict):
        items = list(payload.items())
    elif isinstance(payload, list):
        for item in payload:
            if not isinstance(item, dict):
                continue
            items.append((_clean(item.get("name")), item.get("url")))
    mapping: dict[str, str] = {}
    for name, url in items:
        field_name = _clean(name)
        viewer_url = normalize_field_map_viewer_url(url)
        if field_name and viewer_url:
            mapping[field_name] = viewer_url
    return mapping


def serialize_field_map_urls(mapping: dict[str, str] | None) -> str:
    cleaned = parse_field_map_urls(json.dumps(mapping or {}))
    return json.dumps(cleaned, ensure_ascii=False) if cleaned else ""


def normalize_field_map_urls_json(raw_json: object) -> str:
    return serialize_field_map_urls(parse_field_map_urls(raw_json))


def lookup_field_map_url(field_name: object, mapping: object) -> str:
    wanted = print_order_match_key(field_name)
    if not wanted:
        return ""
    urls = parse_field_map_urls(json.dumps(mapping) if isinstance(mapping, dict) else mapping)
    exact = _clean(field_name)
    if exact and urls.get(exact):
        return urls[exact]
    for name, url in urls.items():
        if print_order_match_key(name) == wanted:
            return url
    return ""


def rename_field_map_url_key(raw_json: object, old_name: object, new_name: object) -> str:
    mapping = parse_field_map_urls(raw_json)
    old_key = print_order_match_key(old_name)
    next_name = _clean(new_name)
    if not mapping or not old_key or not next_name:
        return serialize_field_map_urls(mapping)
    remapped: dict[str, str] = {}
    moved_url = ""
    for name, url in mapping.items():
        if print_order_match_key(name) == old_key:
            moved_url = url
            continue
        remapped[name] = url
    if moved_url:
        remapped[next_name] = moved_url
    return serialize_field_map_urls(remapped)


def drop_field_map_url_key(raw_json: object, field_name: object) -> str:
    mapping = parse_field_map_urls(raw_json)
    drop_key = print_order_match_key(field_name)
    if not mapping or not drop_key:
        return serialize_field_map_urls(mapping)
    remapped = {
        name: url
        for name, url in mapping.items()
        if print_order_match_key(name) != drop_key
    }
    return serialize_field_map_urls(remapped)
