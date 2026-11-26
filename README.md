# Fortnite Battle Royale Gameplay Updates — Steam RSS Feed

This repository publishes a filtered RSS 2.0 feed for Fortnite gameplay changes. It is designed for Steam's Millennium External Data Sources plugin.

## What it tracks

- Battle Royale/Athena ranged weapon definitions added or removed
- Weapon balance/stat data changes
- Weapons entering or leaving Battle Royale loot pools
- Live Battle Royale loot-pool row changes, including values affected by hotfixes

Cosmetic-only changes, Item Shop rotations, outfits, emotes, Jam Tracks and promotional stories are excluded.

## Data source and limitations

The project reads the public, no-key endpoints documented by FN Api. The weapons endpoint exposes weapon definitions, gameplay tags and balance stats from the game files. The Battle Royale loot-pool search endpoint includes live loot data with Epic cloudstorage hotfixes applied. The version endpoint supplies the current game build.

FN Api is an independent third-party service, not an Epic Games API, publisher, partner or endorsement. This feed is not an official Epic Games announcement feed. It is a game-data change tracker. It may not capture map/POI changes, every bug fix, or server-side adjustments not exposed through the tracked weapon and loot-pool data.

Documentation: https://fn-api.cc/docs

## Automatic updates

GitHub Actions checks every six hours. GitHub may delay scheduled workflows. To run it manually:

1. Open Actions.
2. Select Update Fortnite gameplay RSS feed.
3. Click Run workflow and select main.

The first successful run creates a baseline notice. It does not claim a new patch was released. Later entries are created only when tracked weapon or Battle Royale loot-pool data changes.

## Publish through GitHub Pages

1. Open Settings, then Pages.
2. Under Build and deployment, select Deploy from a branch.
3. Choose branch main and folder /(root).
4. Save.

The feed URL is:

https://YOUR-GITHUB-USERNAME.github.io/fortnite-gameplay-feed/feed.xml

Replace the username with your GitHub username. Open that URL in a browser; it should display RSS/XML. Then paste the URL into the Fortnite shortcut's Millennium External Data Sources feed field.

## Local tests

Requires Python 3.10+.

Install dependencies with: pip install -r requirements.txt

Run tests with: python -m unittest discover -s tests -v

Generate feed with: python scripts/build_feed.py

The script writes feed.xml and data/state.json.
