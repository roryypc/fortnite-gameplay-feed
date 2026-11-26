# Fortnite Battle Royale Gameplay Updates — Steam RSS Feed

This repository publishes a filtered RSS 2.0 feed for Fortnite Battle Royale gameplay changes. It is designed for Steam's Millennium **External Data Sources** plugin.

## What appears in the feed

- Recent historical weapon and loot-pool changes backfilled from Fortnite.GG's dated weapon-change tracker
- Battle Royale/Athena ranged weapon definitions added or removed in future snapshots
- Weapon balance/stat data changes
- Weapons entering or leaving Battle Royale loot pools
- Live Battle Royale loot-pool row changes

Cosmetic-only changes, Item Shop rotations, outfits, emotes, Jam Tracks and promotional stories are excluded.

## Data sources and limitations

**Historical backfill:** The first feed includes five dated entries covering November 12–22, 2026, sourced from the publicly visible [Fortnite.GG Weapon Changes tracker](https://fortnite.gg/weapons/changes). These are historical community-tracker records, not official Epic Games announcements and not changes detected by this repository's own initial snapshot.

**Ongoing monitoring:** GitHub Actions compares snapshots from the public, no-key [FN Api](https://fn-api.cc/docs) endpoints. It tracks Battle Royale/Athena ranged weapon definitions, weapon-stat values, and live Battle Royale loot-pool rows. FN Api is an independent third-party service, not an Epic Games API, publisher, partner or endorsement.

The feed may not capture map/POI changes, every bug fix, or server-side adjustments not exposed through the tracked weapon and loot-pool data. It is a gameplay-change tracker, not a complete Epic patch-note feed.

## Automatic updates

GitHub Actions checks every six hours. GitHub may delay scheduled workflows. To run it manually:

1. Open **Actions**.
2. Select **Update Fortnite gameplay RSS feed**.
3. Click **Run workflow** and select main.

The first live snapshot establishes a baseline. Historical entries are supplied separately by data/backfill.json. Later feed entries are generated only when tracked live gameplay data changes.

## Publish through GitHub Pages

1. Open **Settings → Pages**.
2. Under **Build and deployment**, select **Deploy from a branch**.
3. Choose branch main and folder /(root).
4. Save.

The feed URL is:

https://YOUR-GITHUB-USERNAME.github.io/fortnite-gameplay-feed/feed.xml

Replace the username with your GitHub username. Open that URL in a browser; it should display RSS/XML. Then paste the URL into the Fortnite shortcut's Millennium **External Data Sources** feed field.

## Local tests

Requires Python 3.10+.

Install dependencies with: pip install -r requirements.txt

Run tests with: python -m unittest discover -s tests -v

Generate feed with: python scripts/build_feed.py

The script writes feed.xml and data/state.json.
