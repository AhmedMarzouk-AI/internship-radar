# internship-radar

Watches public job boards for AI/ML internships and early-career roles that someone in Egypt, or working remotely, could actually get, then writes a ranked daily digest you can read in two minutes.

I built this because finding a paid AI/ML internship from Tanta means checking five job boards every morning and still missing things. This does the checking, drops what does not fit, removes the same job listed twice, and ranks what is left.

- **Fetching** from five public APIs, no scraping. Four need no key at all; Adzuna needs a free one and the tool runs fine without it.
- **Filtering** on role, seniority, location and pay, with the rules in one readable file (`internship_radar/filters.py`).
- **Deduplication** across boards with fuzzy title and company matching, so the same job from two boards shows up once.
- **Output** as a scored Markdown digest, a standalone HTML page, and JSON, from a CLI.
- **Scheduled** with a GitHub Actions cron that commits the fresh digest back to the repo.

## What it found on a real run

This is the actual output of `python -m internship_radar run` on 24 December 2026, trimmed to the top of the list. Nothing here is mocked: 1,456 postings were fetched live, 17 survived the filter, in 3.9 seconds.

```
internship-radar 1.0.0 - fetching remotive, arbeitnow, adzuna, jobicy, himalayas
  remotive   ok         12 postings  12 live postings on the board
  arbeitnow  ok       1200 postings  4 pages
  adzuna     skipped     0 postings  no credentials: set ADZUNA_APP_ID and ADZUNA_APP_KEY
  jobicy     ok        184 postings  industries=data-science,engineering
  himalayas  ok         60 postings  3 pages
  filter: kept 17, dropped 1439, too old 0 (>60d)
  dedupe: 17 -> 17 (0 merged)
  state: 17 postings tracked, 17 new this run
  done in 3.9s - 17 postings shown
```

| # | score | role | company | where | pay | posted | board |
|---|---|---|---|---|---|---|---|
| 1 | 91 | Machine Learning / Computer Graphics Engineer (remote part/full time) - Junior/Mid/Senior | Imnoo AG | Remote job | paid (source says so) | 1 day ago | arbeitnow |
| 2 | 86 | AI CAD CAM IoT Engineer / Tinkerer CNC - Junior/Mid/Senior | Imnoo AG | Remote job | not stated | 1 day ago | arbeitnow |
| 3 | 73 | Junior Business Data Analyst | Cefetra Group BV | Alkmaar, Netherlands | paid (source says so) | 3 days ago | arbeitnow |
| 4 | 70 | Full-Stack Developer | Fluence International | Worldwide | $3.5k-$5k/month | 25 days ago | remotive |
| 5 | 69 | AI Engineer (m/w/d) | Natuvion GmbH | Remote job | not stated | 1 day ago | arbeitnow |
| 6 | 69 | AI Research Engineer - Applied AI | Vesoma | Munich | not stated | 2 days ago | arbeitnow |
| 7 | 52 | Distributed Systems Testing Software Engineer, Python / Go | Canonical | Anywhere | paid (source says so) | 2 days ago | jobicy |

The full run is committed as `data/digest.md`, which GitHub renders below, so you can see exactly what it produced without running anything. The HTML page is generated on every run and is not committed, which keeps the repository's language label on Python rather than HTML.

## Sources, and what each one did

| Source | Key needed | Status on 2026-12-24 | Notes |
|---|---|---|---|
| Remotive (`remotive.com/api/remote-jobs`) | no | works, 12 postings | The public feed returned only 12 postings on this run. It used to return the whole board, so treat this source as small right now. The tool handles a small payload without special-casing it. |
| Arbeitnow (`arbeitnow.com/api/job-board-api`) | no | works, 1,200 postings across 4 pages | A German board. Most rows are onsite German jobs that the filter drops. It is still the largest live feed available without a key. |
| Jobicy (`jobicy.com/api/v2/remote-jobs`) | no | works, 184 postings | Filtered to the `data-science` and `engineering` industries. Best signal-to-noise of the four. |
| Himalayas (`himalayas.app/jobs/api`) | no | works, 60 postings | Almost every row is restricted to the US, so the filter drops nearly all of them. Kept because it costs one request. |
| Adzuna (`api.adzuna.com`) | **yes, free** | skipped: no credentials | The only source with an Egypt endpoint (`eg`), so it is the one that would find Cairo internships. Set `ADZUNA_APP_ID` and `ADZUNA_APP_KEY` to switch it on. Without them the run reports it as skipped and carries on. |

A dead source never kills a run: it is reported as failed with the error, and the digest is still written from whatever else answered.

## Install and run

```bash
git clone https://github.com/AhmedMarzouk-AI/internship-radar.git
cd internship-radar
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python -m internship_radar run                 # only postings not seen before
python -m internship_radar run --include-seen  # everything that passes the filter
python -m internship_radar probe               # just check which sources are alive
python -m internship_radar eval-dedupe         # score the deduper on labelled pairs
```

Useful flags on `run`: `--sources remotive jobicy`, `--top 10`, `--max-age-days 30`, `--out dir`, `--state path/to/seen.sqlite`, `--strict` (exit 2 if every source fails).

### Switching on Adzuna (free)

1. Register at <https://developer.adzuna.com/> and create an application.
2. Copy the Application ID and Application Key.
3. `export ADZUNA_APP_ID=... ADZUNA_APP_KEY=...`, or put them in a `.env` and export it, or add them as repository secrets for the scheduled run. `.env.example` lists both names. No key is ever committed.

## Running it on a schedule

`.github/workflows/radar.yml` runs the digest every day at 06:00 UTC (08:00 Cairo) and on demand from the Actions tab. It installs the requirements, runs `python -m internship_radar run --include-seen --out data`, commits `data/digest.md`, `data/digest.html` and `data/run-summary.json` back to the repository, and uploads the digest as a build artifact kept for 30 days.

Adzuna keys are read from repository secrets, so adding them is a settings change, not a code change. Plain cron works too:

```cron
0 6 * * * cd /path/to/internship-radar && .venv/bin/python -m internship_radar run --include-seen >> radar.log 2>&1
```

The SQLite file in `state/` is what makes a daily run a daily delta: postings already seen are stored there and skipped unless you pass `--include-seen`. Delete `state/seen.sqlite` to start over.

## How the filter and the score work

The gate in `filters.py` is title-first on purpose. A role keyword in the body of a "Payroll Manager" advert does not make it an ML job, so the title has to name the field, or the title has to say intern/graduate/junior and the opening of the description has to name it in full ("machine learning", not "AI"). Then:

| Check | Drops |
|---|---|
| Role | no AI/ML/DS keyword in the title; off-field titles (sales, talent, payroll, HR) |
| Seniority | senior, lead, principal, staff, manager, director, 5+ years, unless the title also says intern or junior |
| Location | onsite roles in a named foreign country; US-only remote roles |
| Pay | nothing is dropped for being unpaid, it is flagged instead, because an unpaid internship is still worth knowing about |

Matching is on word boundaries, so `ml` does not fire inside `html` and `ai` does not fire inside `email`. The survivors are scored 0-100:

| Component | Points |
|---|---|
| Role: strong / adjacent | 40 / 18 |
| Early-career wording in the title | 25, or 8 without it |
| Location: Egypt / MENA / remote | 20 / 15 / 11 |
| Paid / not stated / unpaid | 10 / 5 / 0 |
| Freshness: <=3d / <=7d / <=21d / <=45d | 5 / 4 / 2.5 / 1 |

The score components are kept per posting in `data/digest.json`, so every rank is explainable.

## Deduplication

Two postings are the same job when the companies match closely **and** the titles match closely (`rapidfuzz.token_set_ratio`, 90 and 88 respectively), or when their URLs match after stripping tracking parameters. Company names lose legal suffixes (`GmbH`, `B.V.`, `Inc`), titles lose board noise (`(Remote)`, `- Full-time`), and matching is transitive, so three copies collapse into one entry that lists every board it appeared on.

Measured with `python -m internship_radar eval-dedupe` on 26 hand-labelled pairs in `tests/fixtures/labelled_pairs.json` (13 same-job, 13 different-job):

```
labelled pairs: 26  (same: 13, different: 13)
precision 1.000  recall 1.000  accuracy 1.000
```

That set is small and I built it from postings I had just fetched, so read it as "the rules behave as intended", not as a real-world accuracy figure. A larger labelled set is the obvious next step, and the number would be published even if it were worse.

On this particular run zero duplicates were merged: the five boards simply did not list the same job that morning. The deduper still ran over every candidate pair.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

24 tests, no network: source parsers run against recorded payloads, and the filter, deduper and renderers are tested on constructed postings. They cover the cases that actually broke during development, including `lead data scientist` slipping past a trailing-space keyword and `B.V.` surviving company normalisation.

## Known limits

- **No Egypt board without a key.** Adzuna is the only source here with an Egyptian endpoint. With no key, the digest is remote-only.
- **Onsite European roles still leak in.** Arbeitnow rows that say "remote-friendly" in the body sometimes land in the "Stretch or adjacent" band even when the office is in Amsterdam or Zurich. The location check is a heuristic over text, not a geocoder.
- **Pay detection is text-based.** A posting that says "competitive salary" counts as paid. Only explicit unpaid wording counts as unpaid.
- **No embeddings or LLM.** Relevance is keywords plus the scoring table, which is why it is fast and free, and why it misses a well-written advert that never names the field.
- **The state file is local.** Two machines running it keep two different ideas of "already seen".

## Layout

```
internship_radar/
  sources.py   five fetchers, each returning Postings plus a SourceStatus
  filters.py   role, seniority, location and pay rules
  dedupe.py    fuzzy cross-board duplicate collapsing
  scoring.py   0-100 ranking with per-component points
  render.py    Markdown, HTML and JSON output
  state.py     SQLite memory of what has already been shown
  cli.py       run / probe / eval-dedupe
tests/         24 offline tests plus the labelled duplicate pairs
.github/workflows/radar.yml   the daily scheduled run
data/          the committed digest from the last run
```

## License

MIT.
