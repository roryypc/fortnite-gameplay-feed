#!/usr/bin/env python3
"""Build a gameplay-only Fortnite RSS feed from FNDB's patch tracker.

Source: https://fndb.gg/patch-notes/
FNDB is an independent tracker, not an Epic Games publication.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import sys
import time
from datetime import date, datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from typing import Any
from urllib.parse import urljoin
import xml.etree.ElementTree as ET

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
STATE_PATH = DATA_DIR / "state.json"
FEED_PATH = ROOT / "feed.xml"
INDEX_URL = os.getenv("FNDB_PATCH_INDEX", "https://fndb.gg/patch-notes/")
USER_AGENT = "FortniteGameplayFeed/1.0 (+https://github.com/)"
MAX_ITEMS = 50

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")


def text_of(node: Any) -> str:
    return re.sub(r"\s+", " ", node.get_text(" ", strip=True)).strip()


def cells_of(row: Any) -> list[str]:
    return [text_of(cell) for cell in row.find_all(["th", "td"])]


def int_from_cell(value: str) -> int | None:
    match = re.search(r"\b(\d[\d,]*)\b", value.replace("−", "-"))
    if not match:
        return None
    return int(match.group(1).replace(",", ""))


def parse_index(html: str, base_url: str = INDEX_URL) -> list[dict[str, Any]]:
    """Read the version table, tolerating extra navigation tables on the page."""
    soup = BeautifulSoup(html, "html.parser")
    required = {"version", "first seen", "weapons added", "vaulted", "stat changes", "hotfix days"}
    versions: list[dict[str, Any]] = []

    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if not rows:
            continue
        headers = [text_of(c).lower() for c in rows[0].find_all(["th", "td"])]
        if not required.issubset(set(headers)):
            continue
        indexes = {name: headers.index(name) for name in required}
        for row in rows[1:]:
            cells = cells_of(row)
            if len(cells) <= max(indexes.values()):
                continue
            link = row.find("a", href=True)
            if not link:
                continue
            href = urljoin(base_url, link["href"])
            match = re.search(r"/patch-notes/(\d+-\d+)/?", href)
            if not match:
                continue
            slug = match.group(1)
            version_text = text_of(link)
            date_match = re.search(r"\d{4}-\d{2}-\d{2}", cells[indexes["first seen"]])
            if not date_match:
                continue
            values = {}
            valid = True
            for column, key in (("weapons added", "added"), ("vaulted", "vaulted"),
                                ("stat changes", "stat_changes"), ("hotfix days", "hotfix_days")):
                value = int_from_cell(cells[indexes[column]])
                if value is None:
                    valid = False
                    break
                values[key] = value
            if not valid:
                continue
            versions.append({
                "slug": slug,
                "version": version_text if version_text.lower().startswith("v") else f"v{version_text}",
                "date": date_match.group(0),
                "url": href,
                **values,
            })
        if versions:
            break

    if not versions:
        raise RuntimeError("Could not find FNDB's expected patch-version table. The page layout may have changed; feed was not overwritten.")
    return versions


def extract_section_list(soup: BeautifulSoup, pattern: str) -> list[str]:
    rx = re.compile(pattern, re.I)
    for heading in soup.find_all(["h2", "h3", "h4"]):
        if rx.search(text_of(heading)):
            items: list[str] = []
            for sibling in heading.find_all_next():
                if sibling.name in {"h2", "h3", "h4"}:
                    break
                if sibling.name == "li":
                    value = text_of(sibling)
                    if value and value not in items:
                        items.append(value)
            return items
    return []


def extract_stat_rows(soup: BeautifulSoup) -> list[str]:
    changes: list[str] = []
    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if len(rows) < 2:
            continue
        headers = [text_of(c).lower() for c in rows[0].find_all(["th", "td"])]
        normalized = [re.sub(r"[^a-z]", "", h) for h in headers]
        wanted = {"weapon", "rarity", "stat", "before", "after"}
        if not wanted.issubset(set(normalized)):
            continue
        ix = {key: normalized.index(key) for key in wanted}
        for row in rows[1:]:
            cells = cells_of(row)
            if len(cells) <= max(ix.values()):
                continue
            weapon = cells[ix["weapon"]]
            rarity = cells[ix["rarity"]]
            stat = cells[ix["stat"]]
            before = cells[ix["before"]]
            after = cells[ix["after"]]
            changes.append(f"{weapon} ({rarity}): {stat} {before} → {after}")
    return changes


def parse_detail(html: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    added = extract_section_list(soup, r"Weapons added")
    vaulted = extract_section_list(soup, r"Weapons vaulted")
    stat_rows = extract_stat_rows(soup)

    # The first body paragraph below the H1 is a helpful source summary, but
    # counts from the version index remain authoritative for filtering.
    lead = ""
    h1 = soup.find("h1")
    if h1:
        for node in h1.find_all_next(["p", "div"]):
            candidate = text_of(node)
            if candidate and len(candidate) > 35:
                lead = candidate
                break

    return {"added_names": added, "vaulted_names": vaulted, "stat_rows": stat_rows, "lead": lead}


def has_gameplay_impact(row: dict[str, Any]) -> bool:
    # Cosmetics are deliberately excluded. Hotfix days count as gameplay
    # impact only when FNDB reports them on its weapon-change tracker.
    return any(row.get(k, 0) > 0 for k in ("added", "vaulted", "stat_changes", "hotfix_days"))


def build_description(row: dict[str, Any], detail: dict[str, Any], is_revision: bool) -> str:
    lines = []
    if is_revision:
        lines.append("Additional gameplay changes were detected for this existing Fortnite version.")
    lines.append(f"Version: {row['version']}")
    lines.append(f"First seen in game files: {row['date']}")
    lines.append(
        "Gameplay tracker: "
        f"{row['added']} weapon variants added; {row['vaulted']} vaulted; "
        f"{row['stat_changes']} weapon-stat changes; {row['hotfix_days']} hotfix day(s) recorded."
    )
    if detail["added_names"]:
        lines.append("Weapons added: " + "; ".join(detail["added_names"][:15]))
    if detail["vaulted_names"]:
        lines.append("Weapons vaulted: " + "; ".join(detail["vaulted_names"][:15]))
    if detail["stat_rows"]:
        lines.append("Weapon stat changes: " + "; ".join(detail["stat_rows"][:20]))
    lines.append("Source: FNDB, an independent Fortnite game-file tracker. Not an Epic Games publication.")
    lines.append("Cosmetic-only changes are intentionally excluded from this feed.")
    return "\n\n".join(lines)


def load_state() -> dict[str, Any]:
    if not STATE_PATH.exists():
        return {"schema_version": 1, "versions": {}, "items": []}
    try:
        data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        if not isinstance(data.get("versions"), dict) or not isinstance(data.get("items"), list):
            raise ValueError("Invalid state schema")
        return data
    except Exception as exc:
        raise RuntimeError(f"Cannot read {STATE_PATH}: {exc}") from exc


def fingerprint(row: dict[str, Any], detail: dict[str, Any]) -> str:
    relevant = {
        "added": row["added"],
        "vaulted": row["vaulted"],
        "stat_changes": row["stat_changes"],
        "hotfix_days": row["hotfix_days"],
        "added_names": detail["added_names"],
        "vaulted_names": detail["vaulted_names"],
        "stat_rows": detail["stat_rows"],
    }
    raw = json.dumps(relevant, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


def fetch(url: str) -> str:
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            response = requests.get(url, timeout=30, headers={"User-Agent": USER_AGENT})
            response.raise_for_status()
            if len(response.text) < 500:
                raise RuntimeError(f"Response from {url} was unexpectedly short")
            return response.text
        except Exception as exc:  # retry transient tracker/network failures
            last_error = exc
            if attempt < 2:
                time.sleep(2 ** attempt)
    raise RuntimeError(f"Could not fetch {url}: {last_error}")


def make_feed(items: list[dict[str, Any]]) -> bytes:
    rss = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(rss, "channel")
    ET.SubElement(channel, "title").text = "Fortnite Gameplay Updates — Weapons & Balance"
    ET.SubElement(channel, "link").text = "https://fndb.gg/patch-notes/"
    ET.SubElement(channel, "description").text = (
        "Filtered Fortnite Battle Royale gameplay changes: weapon additions, vaults, "
        "weapon-stat changes and tracked hotfixes. Cosmetics-only entries are excluded. "
        "Unofficial feed based on FNDB game-file tracking; not affiliated with Epic Games."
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
        ET.SubElement(node, "category").text = "Gameplay Update"
    return ET.tostring(rss, encoding="utf-8", xml_declaration=True)


def main() -> int:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    state = load_state()
    index_html = fetch(INDEX_URL)
    rows = parse_index(index_html)
    logging.info("Found %d Fortnite versions in FNDB's patch tracker", len(rows))

    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    versions = state["versions"]
    items = state["items"]
    added_count = 0
    details_failed = 0

    # Index order is newest first. On the first run this seeds recent gameplay
    # history; later runs append only versions whose gameplay fingerprint changed.
    for row in rows:
        if not has_gameplay_impact(row):
            versions.setdefault(row["slug"], "no-gameplay-impact")
            continue
        try:
            detail_html = fetch(row["url"])
            detail = parse_detail(detail_html)
        except Exception as exc:
            details_failed += 1
            logging.warning("Skipping %s until next run: %s", row["version"], exc)
            continue

        digest = fingerprint(row, detail)
        prior = versions.get(row["slug"])
        if prior != digest:
            is_revision = prior not in (None, "no-gameplay-impact")
            if prior == "no-gameplay-impact":
                is_revision = False
            if row["added"] and row["vaulted"]:
                headline = f"{row['added']} weapon variants added · {row['vaulted']} vaulted"
            elif row["added"]:
                headline = f"{row['added']} weapon variants added"
            elif row["vaulted"]:
                headline = f"{row['vaulted']} weapon variants vaulted"
            elif row["stat_changes"]:
                headline = f"{row['stat_changes']} weapon-stat changes"
            else:
                headline = f"{row['hotfix_days']} hotfix day(s) tracked"
            if is_revision:
                title = f"Fortnite {row['version']} — additional gameplay changes"
                published = now
            else:
                title = f"Fortnite {row['version']} — {headline}"
                published = datetime.combine(date.fromisoformat(row["date"]), datetime.min.time(), tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")

            items.append({
                "guid": f"fndb-{row['slug']}-{digest}",
                "title": title,
                "link": row["url"],
                "published": published,
                "description": build_description(row, detail, is_revision),
                "version": row["version"],
            })
            versions[row["slug"]] = digest
            added_count += 1

    if not items:
        raise RuntimeError("No gameplay-impacting patch entries were found. Feed and state were left unchanged.")

    # Keep history bounded and state compact.
    items = sorted(items, key=lambda item: item["published"], reverse=True)[:MAX_ITEMS]
    state["items"] = items
    state["versions"] = versions
    feed_bytes = make_feed(items)

    # Only replace the feed after all required processing and XML generation succeeded.
    FEED_PATH.write_bytes(feed_bytes)
    STATE_PATH.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    logging.info("Feed ready: %d items; %d new/changed gameplay entries; %d detail fetch failures", len(items), added_count, details_failed)
    logging.info("Wrote %s", FEED_PATH)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        logging.error("Feed build failed: %s", exc)
        raise SystemExit(1)
