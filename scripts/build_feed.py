#!/usr/bin/env python3
"""Generate a gameplay-only Fortnite RSS feed from live game-data snapshots.

Data source: FN Api (https://fn-api.cc), an independent, unaffiliated service.
It exposes current weapon definitions and live Battle Royale loot-pool data
from the game files. This script compares snapshots; it does not scrape pages.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from typing import Any
import xml.etree.ElementTree as ET

import requests

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
STATE_PATH = DATA_DIR / "state.json"
FEED_PATH = ROOT / "feed.xml"
BACKFILL_PATH = DATA_DIR / "backfill.json"
API_BASE = os.getenv("FN_API_BASE", "https://prod.fn-api.cc/v1").rstrip("/")
API_DOCS = "https://fn-api.cc/docs"
USER_AGENT = "FortniteGameplayFeed/2.0 (GitHub Actions; gameplay snapshot RSS)"
PAGE_SIZE = 1000
MAX_PAGES = 10
MAX_ITEMS = 50

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")


def _unwrap(payload: Any) -> Any:
    """FN Api returns direct payloads for these endpoints; accept envelopes too."""
    if isinstance(payload, dict):
        if payload.get("statusCode") or payload.get("error"):
            raise RuntimeError(f"API error response: {payload}")
        if "status" in payload and payload.get("status") not in (200, 201, None):
            raise RuntimeError(f"API returned status {payload.get('status')}: {payload}")
        if "data" in payload:
            return payload["data"]
    return payload


def _collection(data: Any) -> tuple[list[dict[str, Any]], int | None]:
    """Extract a paged record list from either an array or common API envelopes."""
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)], None
    if not isinstance(data, dict):
        raise RuntimeError(f"Expected a JSON object or array, got {type(data).__name__}")

    total = data.get("total") or data.get("totalCount") or data.get("count")
    try:
        total = int(total) if total is not None else None
    except (TypeError, ValueError):
        total = None

    preferred = ("weapons", "items", "results", "entries", "records", "lootpool", "lootPool", "rows", "data")
    for key in preferred:
        value = data.get(key)
        if isinstance(value, list):
            return [x for x in value if isinstance(x, dict)], total
        if isinstance(value, dict):
            try:
                nested, nested_total = _collection(value)
                if nested:
                    return nested, nested_total or total
            except RuntimeError:
                pass

    values = [v for v in data.values() if isinstance(v, dict)]
    if values and len(values) == len(data):
        return values, total

    raise RuntimeError(f"Could not find a record array in API response. Keys: {list(data)[:20]}")


def api_get(path: str, params: dict[str, Any] | None = None) -> Any:
    url = f"{API_BASE}/{path.lstrip('/')}"
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            response = requests.get(
                url,
                params=params or {},
                headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
                timeout=40,
            )
            response.raise_for_status()
            try:
                return _unwrap(response.json())
            except ValueError as exc:
                raise RuntimeError(f"{url} did not return valid JSON") from exc
        except Exception as exc:
            last_error = exc
            if attempt < 2:
                time.sleep(2 ** attempt)
    raise RuntimeError(f"Could not fetch {url}: {last_error}")


def fetch_records(path: str, filters: dict[str, Any]) -> list[dict[str, Any]]:
    all_records: list[dict[str, Any]] = []
    for page in range(MAX_PAGES):
        params = {**filters, "limit": PAGE_SIZE, "offset": page * PAGE_SIZE}
        data = api_get(path, params)
        records, total = _collection(data)
        if not records:
            if page == 0:
                raise RuntimeError(f"{path} returned no records for filters {filters}")
            break
        all_records.extend(records)
        if total is not None and len(all_records) >= total:
            break
        if len(records) < PAGE_SIZE:
            break
    else:
        raise RuntimeError(f"{path} exceeded the {MAX_PAGES}-page safety limit")
    return all_records


def record_id(record: dict[str, Any]) -> str:
    for key in ("id", "itemId", "weaponId", "wid", "assetName", "assetPath", "path", "name", "displayName"):
        value = record.get(key)
        if isinstance(value, (str, int)) and str(value).strip():
            return str(value).strip()
    raw = json.dumps(record, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return "record-" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def record_name(record: dict[str, Any]) -> str:
    for key in ("name", "displayName", "weaponName", "itemName", "title", "label"):
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return record_id(record)


def _clean(value: Any) -> Any:
    """Drop presentation-only fields; retain gameplay values and tags."""
    ignored = {"icon", "image", "images", "thumbnail", "artwork", "cdn", "iconUrl", "imageUrl", "thumbnailUrl"}
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in sorted(value.items()) if k not in ignored}
    if isinstance(value, list):
        return [_clean(v) for v in value]
    return value


def records_by_id(records: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {record_id(record): _clean(record) for record in records}


def loot_record_key(record: dict[str, Any]) -> str:
    """Keep the same item distinct across pools/containers when fields exist."""
    item = next(
        (str(record[k]) for k in ("itemId", "item", "weaponId", "id", "name") if isinstance(record.get(k), (str, int))),
        "unknown-item",
    )
    context = []
    for key in ("poolId", "pool", "experience", "mode", "map", "containerId", "container"):
        value = record.get(key)
        if isinstance(value, (str, int)) and str(value):
            context.append(f"{key}={value}")
    return "|".join([item, *context])


def loot_records_by_key(records: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {loot_record_key(record): _clean(record) for record in records}


def _all_strings(value: Any) -> list[str]:
    found: list[str] = []
    if isinstance(value, str):
        found.append(value)
    elif isinstance(value, dict):
        for child in value.values():
            found.extend(_all_strings(child))
    elif isinstance(value, list):
        for child in value:
            found.extend(_all_strings(child))
    return found


def filter_br_weapons(weapons: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Require Battle Royale/Athena identifiers or gameplay tags."""
    output = []
    for record in weapons:
        if any("athena" in text.lower() for text in _all_strings(record)):
            output.append(record)
    if len(output) < 10:
        sample_keys = list(weapons[0]) if weapons else []
        raise RuntimeError(
            "The weapons endpoint did not return enough Athena/Battle Royale-tagged records "
            f"(matched {len(output)} of {len(weapons)}). Sample keys: {sample_keys}. "
            "No feed or state was changed."
        )
    return output


def filter_lootpool_weapons(loot_records: list[dict[str, Any]], weapon_ids: set[str]) -> list[dict[str, Any]]:
    """Keep BR loot-pool rows that point at a weapon from the Athena weapon list."""
    matched: list[dict[str, Any]] = []
    for record in loot_records:
        strings = set(_all_strings(record))
        if strings.intersection(weapon_ids):
            matched.append(record)
            continue
        if any(any(weapon_id in text for weapon_id in weapon_ids if len(weapon_id) >= 8) for text in strings):
            matched.append(record)
    return matched


def diff_maps(old: dict[str, dict[str, Any]], new: dict[str, dict[str, Any]]) -> dict[str, list[str]]:
    old_ids, new_ids = set(old), set(new)
    return {
        "added": sorted(new_ids - old_ids),
        "removed": sorted(old_ids - new_ids),
        "changed": sorted(key for key in old_ids & new_ids if old[key] != new[key]),
    }


def summarize_stat_changes(old: dict[str, Any], new: dict[str, Any], name: str) -> list[str]:
    old_stats = old.get("stats") if isinstance(old.get("stats"), dict) else {}
    new_stats = new.get("stats") if isinstance(new.get("stats"), dict) else {}
    changes = []
    for key in sorted(set(old_stats) | set(new_stats)):
        if old_stats.get(key) != new_stats.get(key):
            changes.append(f"{name}: {key} {old_stats.get(key, '—')} → {new_stats.get(key, '—')}")
            if len(changes) >= 8:
                break
    return changes


def load_state() -> dict[str, Any]:
    if not STATE_PATH.exists():
        return {
            "schema_version": 2,
            "weapons": {},
            "lootpool": {},
            "lootpool_initialized": False,
            "items": [],
            "initialized": False,
        }
    try:
        data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        if not isinstance(data.get("weapons"), dict) or not isinstance(data.get("items"), list):
            raise ValueError("State file is missing the weapons/items objects")
        data.setdefault("lootpool", {})
        data.setdefault("lootpool_initialized", bool(data.get("lootpool")))
        data.setdefault("initialized", bool(data.get("weapons")))
        return data
    except Exception as exc:
        raise RuntimeError(f"Cannot read {STATE_PATH}: {exc}") from exc


def load_backfill() -> list[dict[str, str]]:
    """Load verified historical gameplay entries that predate our first API snapshot."""
    if not BACKFILL_PATH.exists():
        return []
    try:
        raw = json.loads(BACKFILL_PATH.read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            raise ValueError("backfill.json must contain a list")
        required = {"guid", "title", "link", "published", "description"}
        result: list[dict[str, str]] = []
        for index, item in enumerate(raw):
            if not isinstance(item, dict) or not required.issubset(item):
                raise ValueError(f"Backfill entry {index} is missing required fields")
            datetime.fromisoformat(str(item["published"]).replace("Z", "+00:00"))
            result.append({key: str(item[key]) for key in required})
        return result
    except Exception as exc:
        raise RuntimeError(f"Cannot read historical backfill {BACKFILL_PATH}: {exc}") from exc


def make_item(title: str, description: str, link: str, published: str, key: str) -> dict[str, str]:
    return {
        "guid": "fnapi-" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:20],
        "title": title,
        "link": link,
        "published": published,
        "description": description,
    }


def build_description(
    version: str,
    changes: dict[str, list[str]],
    old_weapons: dict[str, Any],
    new_weapons: dict[str, Any],
    loot: dict[str, list[str]],
) -> str:
    lines = [f"Current Fortnite build: {version or 'not reported'}", ""]
    if changes["added"]:
        lines.append("Weapon definitions added: " + "; ".join(record_name(new_weapons[key]) for key in changes["added"][:20]))
    if changes["removed"]:
        lines.append("Weapon definitions removed: " + "; ".join(record_name(old_weapons[key]) for key in changes["removed"][:20]))
    stat_lines = []
    for key in changes["changed"]:
        stat_lines.extend(summarize_stat_changes(old_weapons[key], new_weapons[key], record_name(new_weapons[key])))
    if stat_lines:
        lines.append("Weapon stat changes: " + "; ".join(stat_lines[:20]))
    if loot["added"]:
        lines.append("Newly present in Battle Royale loot pools: " + "; ".join(loot["added"][:20]))
    if loot["removed"]:
        lines.append("No longer present in Battle Royale loot pools: " + "; ".join(loot["removed"][:20]))
    if loot["changed"]:
        lines.append("BR loot-pool rows with changed drop data: " + "; ".join(loot["changed"][:20]))
    lines.extend([
        "",
        "Source: FN Api, an independent service reading current Fortnite game data. Not an Epic Games publication or endorsement.",
        "Only Battle Royale/Athena ranged weapons, their stats and BR loot-pool changes are tracked; cosmetic-only changes are excluded.",
        f"Data methodology and endpoint documentation: {API_DOCS}",
    ])
    return "\n".join(lines)


def make_feed(items: list[dict[str, str]]) -> bytes:
    rss = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(rss, "channel")
    ET.SubElement(channel, "title").text = "Fortnite Battle Royale Gameplay Updates"
    ET.SubElement(channel, "link").text = API_DOCS
    ET.SubElement(channel, "description").text = (
        "Filtered Battle Royale ranged-weapon definitions, weapon-stat and live loot-pool changes. "
        "Cosmetic-only changes are excluded. Unofficial feed powered by FN Api."
    )
    ET.SubElement(channel, "language").text = "en-us"
    ET.SubElement(channel, "generator").text = "Fortnite Gameplay Feed (GitHub Actions)"
    ordered = sorted(items, key=lambda item: item["published"], reverse=True)[:MAX_ITEMS]
    if ordered:
        latest = datetime.fromisoformat(ordered[0]["published"].replace("Z", "+00:00"))
        ET.SubElement(channel, "lastBuildDate").text = format_datetime(latest)
    for item in ordered:
        node = ET.SubElement(channel, "item")
        ET.SubElement(node, "title").text = item["title"]
        ET.SubElement(node, "link").text = item["link"]
        ET.SubElement(node, "guid", {"isPermaLink": "false"}).text = item["guid"]
        published = datetime.fromisoformat(item["published"].replace("Z", "+00:00"))
        ET.SubElement(node, "pubDate").text = format_datetime(published)
        ET.SubElement(node, "description").text = item["description"]
        ET.SubElement(node, "category").text = "Battle Royale Gameplay"
    return ET.tostring(rss, encoding="utf-8", xml_declaration=True)


def main() -> int:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    state = load_state()

    version_data = api_get("version")
    if not isinstance(version_data, dict):
        raise RuntimeError(f"Unexpected /version response type: {type(version_data).__name__}")
    version = str(version_data.get("cleanBuild") or version_data.get("version") or version_data.get("gameVersion") or "unknown")
    logging.info("FN Api current build: %s", version)

    # The query filters to the Athena tag, ranged weapons and entries with resolved balance stats.
    all_weapons = fetch_records("weapons", {"tag": "Athena", "ranged": "true", "hasStats": "true"})
    br_weapons = filter_br_weapons(all_weapons)
    current_weapons = records_by_id(br_weapons)
    logging.info("Loaded %d Athena ranged weapon records", len(current_weapons))

    previous_lootpool = state.get("lootpool", {})
    current_lootpool: dict[str, dict[str, Any]] = previous_lootpool
    lootpool_ok = False
    try:
        br_loot_records = fetch_records("lootpool/search", {"experience": "br"})
        matched_loot = filter_lootpool_weapons(br_loot_records, set(current_weapons))
        current_lootpool = loot_records_by_key(matched_loot)
        lootpool_ok = True
        logging.info(
            "Loaded %d Battle Royale loot-pool weapon rows (%d total BR loot rows)",
            len(current_lootpool),
            len(br_loot_records),
        )
        if not current_lootpool:
            logging.warning("No loot-pool rows matched weapon IDs; weapon definition and stat tracking will continue")
    except Exception as exc:
        logging.warning("Could not read BR loot-pool endpoint; retaining previous loot snapshot: %s", exc)

    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    previous_weapons = state["weapons"]
    items = state["items"]

    # Add a one-time verified historical backfill for changes that predate the
    # first live API snapshot. GUID-based merging makes this safe on every run.
    known_guids = {item.get("guid") for item in items}
    for historical in load_backfill():
        if historical["guid"] not in known_guids:
            items.append(historical)
            known_guids.add(historical["guid"])
            logging.info("Added historical gameplay entry: %s", historical["title"])

    # The initialization notice is useful in the repository state but not as
    # a Steam news item once real historical gameplay entries are available.
    if any(item.get("guid", "").startswith("fortnitegg-") for item in items):
        items = [
            item for item in items
            if not item.get("title", "").startswith("Fortnite gameplay tracker initialized —")
        ]

    if not state.get("initialized") or not previous_weapons:
        description = (
            f"Live baseline captured for Fortnite build {version}.\n"
            f"Tracking {len(current_weapons)} Battle Royale/Athena ranged weapon definitions"
            + (f" and {len(current_lootpool)} active BR loot-pool weapon rows." if current_lootpool else ".")
            + "\nNo patch is being announced by this baseline; subsequent entries will appear only when gameplay data changes.\n"
            + f"Source: FN Api ({API_DOCS}), an independent service; not affiliated with Epic Games."
        )
        items.append(make_item(
            f"Fortnite gameplay tracker initialized — {version}",
            description,
            API_DOCS,
            now,
            f"baseline-{version}-{len(current_weapons)}-{len(current_lootpool)}",
        ))
        logging.info("Initial baseline created; no historical patch changes have been inferred")
    else:
        weapon_diff = diff_maps(previous_weapons, current_weapons)
        lootpool_initialized = bool(state.get("lootpool_initialized", bool(previous_lootpool)))
        if lootpool_ok and lootpool_initialized:
            loot_diff = diff_maps(previous_lootpool, current_lootpool)
        else:
            loot_diff = {"added": [], "removed": [], "changed": []}

        total_changes = sum(len(values) for values in weapon_diff.values()) + sum(len(values) for values in loot_diff.values())
        if total_changes:
            parts = []
            if weapon_diff["added"]:
                parts.append(f"{len(weapon_diff['added'])} ranged weapon definitions added")
            if weapon_diff["removed"]:
                parts.append(f"{len(weapon_diff['removed'])} ranged weapon definitions removed")
            if weapon_diff["changed"]:
                parts.append(f"{len(weapon_diff['changed'])} ranged weapon records changed")
            if loot_diff["added"]:
                parts.append(f"{len(loot_diff['added'])} items entered BR loot pools")
            if loot_diff["removed"]:
                parts.append(f"{len(loot_diff['removed'])} items left BR loot pools")
            if loot_diff["changed"]:
                parts.append(f"{len(loot_diff['changed'])} BR loot-pool rows changed")
            title = f"Fortnite {version} — " + ", ".join(parts)
            description = build_description(version, weapon_diff, previous_weapons, current_weapons, loot_diff)
            digest = hashlib.sha256(json.dumps([weapon_diff, loot_diff, version], sort_keys=True).encode()).hexdigest()
            items.append(make_item(title, description, API_DOCS, now, f"change-{digest}"))
            logging.info("Detected gameplay changes: %s", "; ".join(parts))
        else:
            logging.info("No Battle Royale weapon/stat/loot-pool changes detected; feed remains unchanged")

    state["schema_version"] = 2
    state["version"] = version
    state["weapons"] = current_weapons
    state["lootpool"] = current_lootpool
    state["lootpool_initialized"] = bool(state.get("lootpool_initialized", False) or lootpool_ok)
    state["items"] = sorted(items, key=lambda item: item["published"], reverse=True)[:MAX_ITEMS]
    state["initialized"] = True

    feed_bytes = make_feed(state["items"])
    ET.fromstring(feed_bytes)
    FEED_PATH.write_bytes(feed_bytes)
    STATE_PATH.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    logging.info("Wrote %s with %d RSS entries", FEED_PATH, len(state["items"]))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        logging.error("Feed build failed: %s", exc)
        raise SystemExit(1)
