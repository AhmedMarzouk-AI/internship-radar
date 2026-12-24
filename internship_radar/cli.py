"""Command line entry point: `python -m internship_radar <command>`."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .dedupe import compare, dedupe, normalise_company, normalise_title
from .filters import apply_filter
from .models import Posting, RunReport
from .render import write_outputs
from .scoring import rank
from .sources import SOURCES, fetch_all
from .state import State

DEFAULT_OUT = "data"
DEFAULT_STATE = "state/seen.sqlite"


def _canonical(posting: Posting) -> str:
    key = f"{normalise_company(posting.company)}|{normalise_title(posting.title)}"
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]


def _stale(posting: Posting, max_age_days: int) -> bool:
    age = posting.age_days
    return age is not None and age > max_age_days


def cmd_run(args: argparse.Namespace) -> int:
    started = time.time()
    report = RunReport(started_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))

    print(f"internship-radar {__version__} - fetching {', '.join(args.sources or list(SOURCES))}")
    postings, statuses = fetch_all(args.sources)
    report.sources = statuses
    report.fetched = len(postings)
    for status in statuses:
        state = "skipped" if status.skipped else ("ok" if status.ok else "FAILED")
        print(f"  {status.name:<10} {state:<8} {status.fetched:>4} postings  {status.note}")

    fresh = [p for p in postings if not _stale(p, args.max_age_days)]
    stale = len(postings) - len(fresh)
    kept, dropped = apply_filter(fresh)
    report.after_filter = len(kept)
    print(f"  filter: kept {len(kept)}, dropped {len(dropped)}, "
          f"too old {stale} (>{args.max_age_days}d)")

    unique, merged = dedupe(kept)
    report.duplicates_merged = merged
    print(f"  dedupe: {len(kept)} -> {len(unique)} ({merged} merged)")

    for posting in unique:
        posting.canonical_key = _canonical(posting)
    ranked = rank(unique)

    state = State(args.state)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    new_keys = {p.canonical_key for p in ranked if state.is_new(p)}
    report.new_this_run = state.mark(ranked, now)
    if not args.include_seen:
        ranked = [p for p in ranked if p.canonical_key in new_keys]
    report.shown = len(ranked)
    report.elapsed_s = time.time() - started
    print(f"  state: {state.count()} postings tracked, {report.new_this_run} new this run")

    paths = write_outputs(ranked, report, args.out, args.top)
    state.close()
    print(f"  wrote {paths['markdown']}, {paths['html']}, {paths['json']}")
    print(f"  done in {report.elapsed_s:.1f}s - {report.shown} postings shown")

    if args.strict and not any(s.ok for s in statuses):
        print("all sources failed", file=sys.stderr)
        return 2
    return 0


def cmd_probe(args: argparse.Namespace) -> int:
    postings, statuses = fetch_all(args.sources)
    for status in statuses:
        state = "skipped" if status.skipped else ("ok" if status.ok else "failed")
        print(f"{status.name:<10} {state:<8} {status.fetched:>4} rows  {status.elapsed_ms:>5}ms  {status.note}")
    print(f"total rows: {len(postings)}")
    return 0 if any(s.ok for s in statuses) else 2


def cmd_eval_dedupe(args: argparse.Namespace) -> int:
    """Measure the deduper on the hand-labelled pair set in tests/fixtures."""
    fixture = Path(args.fixture)
    data = json.loads(fixture.read_text(encoding="utf-8"))
    tp = fp = tn = fn = 0
    misses = []
    for case in data["pairs"]:
        a = Posting(**case["a"])
        b = Posting(**case["b"])
        got = compare(a, b).same
        want = bool(case["same"])
        if got and want:
            tp += 1
        elif got and not want:
            fp += 1
            misses.append(("false positive", case["a"]["title"], case["b"]["title"]))
        elif not got and want:
            fn += 1
            misses.append(("false negative", case["a"]["title"], case["b"]["title"]))
        else:
            tn += 1
    total = tp + fp + tn + fn
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    print(f"labelled pairs: {total}  (same: {tp + fn}, different: {tn + fp})")
    print(f"precision {precision:.3f}  recall {recall:.3f}  accuracy {(tp + tn) / total:.3f}")
    for kind, ta, tb in misses[:10]:
        print(f"  {kind}: {ta!r} vs {tb!r}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="internship-radar", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="fetch, filter, dedupe, rank and write the digest")
    run.add_argument("--sources", nargs="*", choices=list(SOURCES), help="subset of sources")
    run.add_argument("--out", default=DEFAULT_OUT, help=f"output directory (default {DEFAULT_OUT})")
    run.add_argument("--state", default=DEFAULT_STATE, help=f"sqlite state file (default {DEFAULT_STATE})")
    run.add_argument("--top", type=int, default=None, help="only render the top N postings")
    run.add_argument("--max-age-days", type=int, default=60, help="drop postings older than this")
    run.add_argument("--include-seen", action="store_true",
                     help="show postings already in the state file (default: new ones only)")
    run.add_argument("--strict", action="store_true", help="exit 2 when every source fails")
    run.set_defaults(func=cmd_run)

    probe = sub.add_parser("probe", help="check each source and print its health")
    probe.add_argument("--sources", nargs="*", choices=list(SOURCES))
    probe.set_defaults(func=cmd_probe)

    ev = sub.add_parser("eval-dedupe", help="score the deduper on the labelled pair set")
    ev.add_argument("--fixture", default="tests/fixtures/labelled_pairs.json")
    ev.set_defaults(func=cmd_eval_dedupe)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
