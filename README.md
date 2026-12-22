# Steak Frites — League History

A living history site for the Steak Frites fantasy football league.

- **Records & fun facts:** all-time leaderboards, blowouts, scoring records, streaks, champions.
- **Per-season recaps:** standings, weekly results, drafts.
- **Owner profiles:** lifetime record, head-to-head matrix, keeper history, full draft history.
- **Ben:** `/ben` compares Katz, Schiff, Wolbransky, and Goldstein with standings, a head-to-head grid, six rivalries, scoring highlights, and every recorded meeting. Season and game-type filters separate regular season, championship playoffs, and consolation games.
- **Weekly power rankings:** phase-aware model scores plus a Google Sheet editor desk for commentary, featured teams, publishing controls, and bounded adjustments.
- **Keeper planner:** pick up to 2 players from your end-of-season roster, see if it's legal under the rules, see the cost (drafted round, or ADP-equivalent for repeat keepers).
  Repeat-keeper costs use current 10-team, 0.5-PPR ADP from Fantasy Football Calculator.

## Architecture

```
.
├── pipeline/        # Python: pulls from ESPN and computes records, keepers, players & rankings
├── data/            # canonical JSON dataset (committed; rebuilt by pipeline)
├── web/             # Next.js 16 app (App Router, TS, Tailwind 4)
├── exports/         # raw CSV + Excel exports (gitignored; from older export_league.py)
└── .github/workflows/              # league + ADP refreshes and auto-redeploys
```

## Local development

```bash
# 1. Pipeline (Python 3.12+)
pip install -r requirements.txt
ESPN_S2='…' SWID='{…}' python -m pipeline.build

# 2. Web app
cd web
npm install
npm run dev          # http://localhost:3000
npm run build        # production build (also catches type errors)
npm run test:records # record-watch ranking, recency, and season-completion checks
npm run test:ben     # Node 22.6+: Ben record edge cases + reconciliation with Versus
```

### Cookies

ESPN now requires authentication for historical seasons even of public leagues. Get
your cookies from a logged-in browser session at fantasy.espn.com → DevTools →
Application → Cookies. You need `espn_s2` and `SWID` (keep the braces on SWID).

The cookies are read from env vars and never written to disk.

## Adding the next season

When the next ESPN season has data:

```bash
CURRENT_YEAR=2026 NEXT_YEAR=2027 \
ESPN_S2='…' SWID='{…}' \
python -m pipeline.build
```

The pipeline automatically treats the current calendar year as the active season
from August onward (and the prior year before August). Environment variables remain
available for an explicit override.

## Deployment (Vercel)

1. Create a Vercel project pointing at this repo, with **root directory = `web/`**.
2. No env vars are needed at build time. The site reads committed JSON and polls
   the published Google Sheet export for editor commentary and ranking overrides.
3. Push to `main` → Vercel auto-deploys.

## Weekly auto-refresh

`.github/workflows/refresh.yml` runs every Tuesday at **9:00am Eastern**,
year-round, with separate catch-up runs at 9:13am, 10:37am and 12:41pm. The explicit
`America/New_York` timezone follows daylight saving time automatically.
GitHub schedules can be delayed or dropped, so 9am is the requested start time,
and actual publication can be later. The Actions run title identifies the
requested cron slot. The run summary lists the latest scored week. A late
scheduled run checks out current `main` after acquiring the refresh lock.

If the Tuesday run is missing, check `gh run list --workflow refresh.yml`.
With no active refresh, `gh workflow run refresh.yml --ref main` dispatches the
same job independently of GitHub's cron scheduler. Verify the resulting week in
the run summary and the live `/api/power-rankings-feed` CSV after deployment.

1. Reads ESPN cookies from repo secrets `ESPN_S2` and `SWID`.
2. Pulls season scores, standings, and player lineups from ESPN.
3. Rebuilds all team/game/season/owner records, player records and MVPs, keepers,
   and power rankings; attempts the ADP refresh (retaining the last file if unavailable).
4. Commits and pushes **all changed files under `data/`** back to `main`.
5. Vercel sees the new commit and rebuilds.

Overlapping league refreshes are serialized and each run has a 15-minute limit.
Active-season pull failures or missing completed-week player lineups fail the
job instead of silently publishing stale records. Unchanged retry runs preserve
generated timestamps and do not create extra commits or deployments.

Set the secrets in GitHub → repo Settings → Secrets → Actions:
- `ESPN_S2` — value of the `espn_s2` cookie
- `SWID` — value of the `SWID` cookie (including the braces)

The refresh also writes `data/power_rankings.json`.
The public `/api/power-rankings-feed` route refreshes the workbook's hidden
`Auto Data` tab. The workbook's hidden `Site Export` tab is read by the site every
five minutes, so commentary and the bounded -5 to +5 adjustment publish without a
new deploy. The model score remains visible beside the edited score for auditability.

Workbook: https://docs.google.com/spreadsheets/d/18-2kfsfmkUnkmHSFqimlgOVYiCECCZ4GQWfSadLS2vM/edit

You can also trigger a manual refresh via the Actions tab → "Refresh league data"
→ Run workflow.

Keeper ADP has its own automatic refresh (`refresh-adp.yml`): daily from May
through August, then weekly on Tuesdays the rest of the year — deliberately
later in the day than the league refresh, which already runs the ADP step.
It uses the free Fantasy Football Calculator half-PPR feed for the league's
current team count, updates the keeper ADP data, and triggers a Vercel rebuild
only through committed data changes.

The retired Newsroom product concept is preserved in
`docs/newsroom-concept.md` for a possible future revival.

### Record book maintenance

`/records` opens on Single Week. Tabs are Single Week, Season (team totals),
NFL Player Single Week, NFL Player Season, Playoffs, NFL Player Playoffs, Championship, Seasons
(MVP history and streaks), and Week 1. Existing `#nfl-players` links still work.
The header lists this season's entries in the displayed all-time top three,
newest week first, and scrolls internally after five entries. Cumulative season highs can qualify during the season; season lows and averages
enter the header after the regular season ends, avoiding partial-season lows.

`pipeline.players` builds regular-season player totals per player/year, combining
fantasy-team changes and counting each player/week once. Overall totals include
recorded starting and BE weeks; IR, unrostered weeks, unplayed matchups, and all
weeks beyond that year's regular-season length are excluded. Coverage starts in
2019 and excludes 2021. Game counts mean recorded lineup weeks (including byes
and inactive weeks), not verified NFL appearances. Bench records show BE points
and weeks. Starter lows and best/worst PPG require six starts. Regular-season
totals are final once every team has played the configured number of games.
Weekly player, bench and team-share records also stop at that cutoff.

NFL Player Playoffs (`#nfl-player-playoffs`) ranks individual games and totals
for a single postseason, overall and by position. Only starters in scored
winners’ bracket games count, including the championship. Byes and consolation
games are excluded. The refresh checks completed rounds for missing games
and lineups independently of the regular-season standings.

Rebuild with `python -m pipeline.players`;
check aggregation with `python -m unittest discover -s tests -p 'test_player_records.py'`.

### Ben page maintenance

`web/src/lib/ben.ts` selects the four canonical owner IDs from season-level team
ownership, so renamed teams and merged co-owner accounts follow the same history
as Versus. `/ben` reads the existing committed season data during the normal site
build; it needs no new pipeline step, credentials, migration, or service.
It honors `meta.excluded_record_years` (currently 2021), skips unplayed/bye entries,
and counts each pair once per week. The dashboard includes all scored game types
by default, with championship-bracket playoffs and consolation games separately
labeled. `web/tests/ben.test.mjs` checks edge cases and reconciles every directed
Ben series with the existing Versus computation.

## Keeper rules (encoded in `pipeline/config.py`)

- Max 2 keepers per team per season
- Rounds 1-3: cannot be kept
- Rounds 4-7: at most 1
- Rounds 8-16: at most 2
- Free agents count as last-round keepers (round 16)
- If a player is kept by the same team for back-to-back seasons or more,
  from season 2+ their keeper cost is their current **10-team, 0.5-PPR ADP**
  (mapped to the equivalent draft round)

## Known limitations

- **Transactions:** ESPN's `recent_activity` endpoint returns
  "Communication Group does not exist" for this league because chat/activity
  was never initialized. The aggregate per-team counters (acquisitions, drops,
  trades) are still present in standings. See conversation history for full
  investigation.
- **Pre-2019 box scores:** ESPN's API doesn't expose player-level lineups for
  2016-2018. Team-level scores per matchup are still available.
- **Pre-2024 keepers:** ESPN's `keeper_status` flag was sparsely populated; what
  shows up is what ESPN recorded.
