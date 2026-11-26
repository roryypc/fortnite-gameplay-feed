# Fortnite Gameplay Updates — Steam RSS Feed

A small GitHub Actions project that publishes a filtered RSS 2.0 feed for Fortnite Battle Royale gameplay changes. It is designed for Steam's Millennium **External Data Sources** plugin.

## What it includes

- Weapon variants added to the game files
- Weapon variants vaulted
- Weapon stat changes recorded by the tracker
- Hotfix days when the tracker reports a gameplay impact
- A link to the relevant version's detail page

## What it intentionally leaves out

- Item Shop rotations
- Outfits, emotes, Jam Tracks, bundles and other cosmetic-only changes
- General Fortnite viral/trending stories

## Data source and limitations

This project reads [FNDB's Fortnite patch tracker](https://fndb.gg/patch-notes/). FNDB says its weapon data is measured from Fortnite's game files and its patch tracker is updated daily. FNDB is an independent community database and is **not affiliated with or endorsed by Epic Games**.

The feed is not an official Epic Games announcement feed. It is a gameplay-change digest derived from the tracker. It currently covers weapon additions, vaults, weapon-stat changes and reported hotfix days. It does **not** reliably detect map/POI changes, every bug fix, server-side tuning that is not reflected in the tracked game files, or all non-weapon gameplay changes. A new version with cosmetic-only changes is deliberately omitted.

Source pages:
- Index: https://fndb.gg/patch-notes/
- Data methodology: https://fndb.gg/about/data-sources/

## Set it up on GitHub

1. Download and extract this project ZIP.
2. On GitHub, create a **new public repository** named `fortnite-gameplay-feed` (or another name you prefer). Do not initialize it with a README, license or `.gitignore` because this project already contains files.
3. Open the empty repository and choose **Add file → Upload files**.
4. Upload the *contents* of the extracted folder, preserving the `.github/workflows`, `scripts`, `data` and `tests` folders. Make sure `.github` is included; on Windows, hidden folders may be hidden in File Explorer.
5. Commit the upload to the `main` branch.
6. Open the repository's **Actions** tab. If GitHub asks you to enable workflows, enable them.
7. Select **Update Fortnite gameplay RSS feed** and click **Run workflow**. Wait for the run to finish successfully. The first run seeds the feed with recent tracked gameplay-impacting versions; later runs only add a new entry when gameplay data changes.
8. Go to **Settings → Pages**. Under **Build and deployment**, choose **Deploy from a branch**, select branch `main` and folder `/(root)`, then save.
9. Once GitHub Pages is published, your feed URL is:

   `https://YOUR-GITHUB-USERNAME.github.io/fortnite-gameplay-feed/feed.xml`

   Replace `YOUR-GITHUB-USERNAME` with your GitHub username. If you used a different repository name, replace `fortnite-gameplay-feed` too.

10. Open that URL in Chrome. It should display RSS/XML. Copy the same URL into the Fortnite shortcut's Millennium **External Data Sources** feed field.

## Automatic refresh

The workflow checks every six hours. GitHub may delay scheduled workflows, and its scheduled workflows run from the default branch. You can also trigger a check manually from **Actions → Update Fortnite gameplay RSS feed → Run workflow**.

## Troubleshooting

- **Actions tab is missing:** open the repository's Settings → Actions → General and make sure actions are allowed.
- **Workflow did not run:** confirm the workflow file exists at `.github/workflows/update-feed.yml` and was committed to the default branch.
- **Pages URL returns 404:** revisit Settings → Pages and confirm deployment from `main` / root; give the first Pages deployment time to publish.
- **The workflow says it cannot find FNDB's version table:** FNDB may have changed its page layout. The script intentionally fails rather than replacing a working feed with an empty one.
- **No new feed items:** the script only publishes when the tracker reports weapon/gameplay changes. Cosmetic-only updates are filtered out by design.

## Run it locally (optional)

Requires Python 3.10+.

```bash
pip install -r requirements.txt
python -m unittest discover -s tests -v
python scripts/build_feed.py
```

The script writes `feed.xml` and `data/state.json`.
