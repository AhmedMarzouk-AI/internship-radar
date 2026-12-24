"""Output: a markdown digest, a standalone HTML page, and JSON."""

from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path

from .models import Posting, RunReport
from .scoring import band

BAND_ORDER = ["Strong match", "Worth a look", "Stretch or adjacent", "Low match"]


def _fmt_pay(posting: Posting) -> str:
    if posting.is_paid is True:
        return posting.salary_text or "paid (source says so)"
    if posting.is_paid is False:
        return "unpaid"
    return "not stated"


def _fmt_age(posting: Posting) -> str:
    age = posting.age_days
    if age is None:
        return "date unknown"
    if age == 0:
        return "today"
    if age == 1:
        return "1 day ago"
    return f"{age} days ago"


def _boards(posting: Posting) -> str:
    boards = [posting.source] + [b for b in posting.also_on if not b.endswith(":2")]
    seen = []
    for board in boards:
        if board not in seen:
            seen.append(board)
    return " + ".join(seen)


def _escape(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ").strip()


def render_markdown(postings: list[Posting], report: RunReport, top: int | None = None) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    rows = postings[:top] if top is not None else postings
    lines = [
        "# AI/ML internship digest",
        "",
        f"Generated {now} - {report.fetched} postings fetched from "
        f"{sum(1 for s in report.sources if s.ok)} live sources, "
        f"{report.after_filter} passed the filter, {report.duplicates_merged} duplicates merged, "
        f"{len(postings)} shown.",
        "",
        "| source | status | postings | note |",
        "|---|---|---|---|",
    ]
    for status in report.sources:
        state = "skipped" if status.skipped else ("ok" if status.ok else "failed")
        lines.append(f"| {status.name} | {state} | {status.fetched} | {_escape(status.note)} |")
    lines.append("")

    for label in BAND_ORDER:
        bucket = [p for p in rows if band(p) == label]
        if not bucket:
            continue
        lines += [f"## {label} ({len(bucket)})", ""]
        lines += ["| # | score | role | company | where | pay | posted | board |",
                  "|---|---|---|---|---|---|---|---|"]
        for i, posting in enumerate(bucket, start=1):
            title = _escape(posting.title)
            lines.append(
                f"| {i} | {posting.score:.0f} | [{title}]({posting.url}) | "
                f"{_escape(posting.company)} | {_escape(posting.location) or ('remote' if posting.remote else 'n/a')} | "
                f"{_fmt_pay(posting)} | {_fmt_age(posting)} | {_boards(posting)} |"
            )
        lines.append("")

    lines += ["## How the score works", "",
              "Role 40 (or 18 adjacent) + early-career wording 25 + location "
              "(Egypt 20, MENA 15, remote 11) + pay 10 (5 if not stated) + freshness 5. "
              "Capped at 100.", ""]
    return "\n".join(lines)


def render_html(postings: list[Posting], report: RunReport, top: int | None = None) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    rows = postings[:top] if top is not None else postings
    e = html.escape

    cards: list[str] = []
    for label in BAND_ORDER:
        bucket = [p for p in rows if band(p) == label]
        if not bucket:
            continue
        cards.append(f'<h2>{e(label)} <span class="count">{len(bucket)}</span></h2><div class="grid">')
        for posting in bucket:
            cards.append(f"""<article class="card">
  <div class="score">{posting.score:.0f}</div>
  <h3><a href="{e(posting.url)}">{e(posting.title)}</a></h3>
  <p class="co">{e(posting.company)}</p>
  <dl>
    <div><dt>Where</dt><dd>{e(posting.location) or ('remote' if posting.remote else 'not stated')}</dd></div>
    <div><dt>Pay</dt><dd>{e(_fmt_pay(posting))}</dd></div>
    <div><dt>Posted</dt><dd>{e(_fmt_age(posting))}</dd></div>
    <div><dt>Board</dt><dd>{e(_boards(posting))}</dd></div>
  </dl>
</article>""")
        cards.append("</div>")

    sources = "".join(
        f"<tr><td>{e(s.name)}</td><td>{'skipped' if s.skipped else ('ok' if s.ok else 'failed')}</td>"
        f"<td>{s.fetched}</td><td>{e(s.note)}</td></tr>" for s in report.sources)

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AI/ML internship digest</title>
<style>
:root {{ --ink:#111; --muted:#5b6470; --line:#e3e6ea; --accent:#0b5fff; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; padding:32px 20px 64px; font:16px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;
        color:var(--ink); background:#fff; }}
main {{ max-width:1040px; margin:0 auto; }}
h1 {{ font-size:28px; margin:0 0 6px; letter-spacing:-0.02em; }}
.sub {{ color:var(--muted); margin:0 0 28px; }}
h2 {{ font-size:18px; margin:36px 0 14px; padding-bottom:8px; border-bottom:1px solid var(--line); }}
.count {{ color:var(--muted); font-weight:400; }}
.grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(300px,1fr)); gap:14px; }}
.card {{ position:relative; border:1px solid var(--line); border-radius:10px; padding:16px 16px 12px; }}
.score {{ position:absolute; top:14px; right:14px; font-variant-numeric:tabular-nums; font-weight:600;
          color:var(--accent); }}
h3 {{ font-size:15px; margin:0 32px 2px 0; line-height:1.35; }}
h3 a {{ color:var(--ink); text-decoration:none; }}
h3 a:hover {{ color:var(--accent); text-decoration:underline; }}
.co {{ margin:0 0 10px; color:var(--muted); font-size:13px; }}
dl {{ display:grid; grid-template-columns:1fr 1fr; gap:6px 10px; margin:0; font-size:12.5px; }}
dl div {{ display:flex; gap:5px; }}
dt {{ color:var(--muted); }}
dd {{ margin:0; }}
table {{ border-collapse:collapse; width:100%; font-size:13px; }}
th,td {{ text-align:left; padding:6px 8px; border-bottom:1px solid var(--line); }}
th {{ color:var(--muted); font-weight:500; }}
footer {{ margin-top:40px; color:var(--muted); font-size:12.5px; }}
</style></head>
<body><main>
<h1>AI/ML internship digest</h1>
<p class="sub">Generated {e(now)} - {report.fetched} postings fetched, {report.after_filter} passed the filter,
{report.duplicates_merged} duplicates merged, {len(postings)} ranked.</p>
{''.join(cards)}
<h2>Sources</h2>
<table><thead><tr><th>Source</th><th>Status</th><th>Postings</th><th>Note</th></tr></thead>
<tbody>{sources}</tbody></table>
<footer>Role 40 + early-career 25 + location 20/15/11 + pay 10 + freshness 5, capped at 100.</footer>
</main></body></html>
"""


def write_outputs(postings: list[Posting], report: RunReport, out_dir: str | Path,
                  top: int | None = None) -> dict[str, Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = {
        "markdown": out / "digest.md",
        "html": out / "digest.html",
        "json": out / "digest.json",
        "summary": out / "run-summary.json",
    }
    paths["markdown"].write_text(render_markdown(postings, report, top), encoding="utf-8")
    paths["html"].write_text(render_html(postings, report, top), encoding="utf-8")
    paths["json"].write_text(json.dumps(
        {"report": report.to_json(), "postings": [p.to_json() for p in postings]},
        indent=2, ensure_ascii=False), encoding="utf-8")
    paths["summary"].write_text(json.dumps(report.to_json(), indent=2), encoding="utf-8")
    return paths
