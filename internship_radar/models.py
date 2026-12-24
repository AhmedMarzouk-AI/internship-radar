"""Core data types for internship-radar."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any, Optional


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class Posting:
    """One job posting, normalised from whatever the source returned."""

    source: str
    source_id: str
    title: str
    company: str
    url: str
    location: str = ""
    remote: Optional[bool] = None
    posted_at: Optional[date] = None
    salary_text: str = ""
    description: str = ""
    tags: list[str] = field(default_factory=list)
    job_type: str = ""

    # filled in by the pipeline
    is_paid: Optional[bool] = None      # None = the source does not say
    paid_evidence: str = ""
    score: float = 0.0
    score_parts: dict[str, float] = field(default_factory=dict)
    reasons: list[str] = field(default_factory=list)
    also_on: list[str] = field(default_factory=list)
    canonical_key: str = ""

    def blob(self) -> str:
        """Text the keyword filters run over: title, tags and description head."""
        head = " ".join([self.title, self.company, self.job_type, " ".join(self.tags)])
        return (head + " " + self.description[:4000]).lower()

    def identity(self) -> str:
        raw = f"{self.source}|{self.source_id}" if self.source_id else f"{self.source}|{self.url}"
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]

    @property
    def age_days(self) -> Optional[int]:
        if self.posted_at is None:
            return None
        return max(0, (_utcnow().date() - self.posted_at).days)

    def to_json(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "source_id": self.source_id,
            "title": self.title,
            "company": self.company,
            "url": self.url,
            "location": self.location,
            "remote": self.remote,
            "posted_at": self.posted_at.isoformat() if self.posted_at else None,
            "salary_text": self.salary_text,
            "tags": self.tags,
            "job_type": self.job_type,
            "is_paid": self.is_paid,
            "paid_evidence": self.paid_evidence,
            "score": round(self.score, 1),
            "score_parts": {k: round(v, 1) for k, v in self.score_parts.items()},
            "reasons": self.reasons,
            "also_on": self.also_on,
            "canonical_key": self.canonical_key,
        }


@dataclass
class SourceStatus:
    """What happened when we called one source."""

    name: str
    ok: bool = False
    fetched: int = 0
    skipped: bool = False
    note: str = ""
    elapsed_ms: int = 0

    def to_json(self) -> dict[str, Any]:
        return {
            "source": self.name,
            "ok": self.ok,
            "fetched": self.fetched,
            "skipped": self.skipped,
            "note": self.note,
            "elapsed_ms": self.elapsed_ms,
        }


@dataclass
class RunReport:
    """Numbers for one run, written to data/run-summary.json."""

    started_at: str
    sources: list[SourceStatus] = field(default_factory=list)
    fetched: int = 0
    after_filter: int = 0
    duplicates_merged: int = 0
    shown: int = 0
    new_this_run: int = 0
    elapsed_s: float = 0.0

    def to_json(self) -> dict[str, Any]:
        return {
            "started_at": self.started_at,
            "elapsed_s": round(self.elapsed_s, 1),
            "fetched": self.fetched,
            "after_filter": self.after_filter,
            "duplicates_merged": self.duplicates_merged,
            "shown": self.shown,
            "new_this_run": self.new_this_run,
            "sources": [s.to_json() for s in self.sources],
        }


_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}


def parse_date(value: Any) -> Optional[date]:
    """Best-effort date parsing across the shapes the sources return."""
    if value in (None, "", 0):
        return None
    if isinstance(value, (int, float)):          # unix seconds (Arbeitnow)
        try:
            return datetime.fromtimestamp(float(value), tz=timezone.utc).date()
        except (OverflowError, OSError, ValueError):
            return None
    text = str(value).strip()
    if not text:
        return None
    text = text.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(text).date()
    except ValueError:
        pass
    for fmt in ("%Y-%m-%d", "%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    m = re.match(r"(\d{1,2})\s+([A-Za-z]{3,9})\s+(\d{4})", text)
    if m and m.group(2)[:3].lower() in _MONTHS:
        try:
            return date(int(m.group(3)), _MONTHS[m.group(2)[:3].lower()], int(m.group(1)))
        except ValueError:
            return None
    return None


def strip_html(html: str, limit: int = 6000) -> str:
    """Turn a job description's HTML into readable text."""
    if not html:
        return ""
    text = re.sub(r"(?is)<(script|style).*?</\1>", " ", html)
    text = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</div>", "\n", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = (text.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<")
                .replace("&gt;", ">").replace("&#39;", "'").replace("&quot;", '"'))
    text = re.sub(r"[ \t\xa0]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()[:limit]
