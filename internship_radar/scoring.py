"""Ranking. A 0-100 score with the components kept so the digest can explain it."""

from __future__ import annotations

from .filters import Verdict, evaluate, location_tier
from .models import Posting

ROLE_POINTS = {"strong": 40.0, "weak": 18.0, "none": 0.0}
LOCATION_POINTS = {"egypt": 20.0, "mena": 15.0, "remote": 11.0, "other": 0.0}
PAID_POINTS = {True: 10.0, None: 5.0, False: 0.0}


def score(posting: Posting, verdict: Verdict | None = None) -> Posting:
    """Fill posting.score and posting.score_parts. Idempotent."""
    verdict = verdict or evaluate(posting)
    parts: dict[str, float] = {}

    parts["role"] = ROLE_POINTS[verdict.role_tier]
    parts["early_career"] = 25.0 if verdict.early_career else 8.0
    parts["location"] = LOCATION_POINTS[verdict.location_tier]
    parts["pay"] = PAID_POINTS[posting.is_paid]

    age = posting.age_days
    if age is None:
        parts["freshness"] = 4.0
    elif age <= 3:
        parts["freshness"] = 5.0
    elif age <= 7:
        parts["freshness"] = 4.0
    elif age <= 21:
        parts["freshness"] = 2.5
    elif age <= 45:
        parts["freshness"] = 1.0
    else:
        parts["freshness"] = 0.0

    posting.score_parts = parts
    posting.score = min(100.0, sum(parts.values()))
    return posting


def rank(postings: list[Posting]) -> list[Posting]:
    for posting in postings:
        score(posting)
    return sorted(postings, key=lambda p: (-p.score, p.company.lower(), p.title.lower()))


def band(posting: Posting) -> str:
    """Human label for a score band, used by the digest headings."""
    if posting.score >= 80:
        return "Strong match"
    if posting.score >= 60:
        return "Worth a look"
    if posting.score >= 40:
        return "Stretch or adjacent"
    return "Low match"
