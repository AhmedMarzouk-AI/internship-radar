"""Cross-source deduplication.

The same job shows up on two boards with a different title suffix and a
different URL, so URL equality is not enough. Two postings are the same job
when the companies match closely AND the titles match closely, or when their
titles match almost exactly and the companies are the same after cleanup.

Matching is transitive: if A matches B and B matches C, all three collapse into
one entry that lists every board it appeared on.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from rapidfuzz import fuzz

from .models import Posting

COMPANY_NOISE = [
    "inc", "inc.", "llc", "ltd", "ltd.", "gmbh", "ag", "bv", "plc", "co.",
    "corp", "corporation", "company", "technologies", "technology", "solutions",
    "labs", "limited", "group", "the",
]

TITLE_NOISE = [
    r"\((?:m|f|d|w|m/w/d|all genders|remote|hybrid|onsite)\)",
    r"\[[^\]]*\]",
    r"\b(?:remote|hybrid|on-?site|full[- ]time|part[- ]time|contract|urgent|"
    r"immediately|hiring now|new|asap)\b",
    r"[-–|,]+\s*$",
]

TITLE_THRESHOLD = 88      # 0-100, rapidfuzz token_set_ratio
COMPANY_THRESHOLD = 90


def normalise_company(name: str) -> str:
    text = (name or "").lower().strip()
    text = re.sub(r"[^\w\s&-]", " ", text)
    text = text.replace(".", "")          # "B.V." -> "bv", which is in COMPANY_NOISE
    tokens = [t for t in text.split() if len(t) > 1 and t not in COMPANY_NOISE]
    return " ".join(tokens)


def normalise_title(title: str) -> str:
    text = (title or "").lower()
    for pattern in TITLE_NOISE:
        text = re.sub(pattern, " ", text)
    text = re.sub(r"[^\w\s+#]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    # "intern - machine learning" and "machine learning intern" are the same job
    tokens = sorted(set(text.split()))
    return " ".join(tokens)


@dataclass
class PairScore:
    same: bool
    title_score: float
    company_score: float
    reason: str


def compare(a: Posting, b: Posting) -> PairScore:
    ta, tb = normalise_title(a.title), normalise_title(b.title)
    ca, cb = normalise_company(a.company), normalise_company(b.company)
    t = fuzz.token_set_ratio(ta, tb)
    c = fuzz.token_set_ratio(ca, cb) if ca and cb else 0.0
    if ca and cb and c >= COMPANY_THRESHOLD and t >= TITLE_THRESHOLD:
        return PairScore(True, t, c, "same company, same title")
    if t >= 97 and (not ca or not cb):
        return PairScore(True, t, c, "identical title, missing company on one side")
    return PairScore(False, t, c, "")


def _merge_into(primary: Posting, other: Posting) -> Posting:
    """Keep the richer record, remember the other board."""
    if other.source not in primary.also_on and other.source != primary.source:
        primary.also_on.append(other.source)
    if other.source == primary.source and other.url and other.url != primary.url:
        primary.also_on.append(f"{other.source}:2")
    if not primary.salary_text and other.salary_text:
        primary.salary_text = other.salary_text
    if len(other.description) > len(primary.description):
        primary.description = other.description
    if primary.posted_at is None or (other.posted_at and other.posted_at < primary.posted_at):
        primary.posted_at = other.posted_at
    if not primary.location and other.location:
        primary.location = other.location
    return primary


def dedupe(postings: list[Posting]) -> tuple[list[Posting], int]:
    """Collapse duplicates. Returns (unique postings, number merged away)."""
    if not postings:
        return [], 0

    parent = list(range(len(postings)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i: int, j: int) -> None:
        ri, rj = find(i), find(j)
        if ri != rj:
            parent[rj] = ri

    by_url = {}
    for idx, posting in enumerate(postings):
        key = posting.url.split("?")[0].rstrip("/").lower()
        if key:
            if key in by_url:
                union(by_url[key], idx)
            else:
                by_url[key] = idx

    # Block on the first company token so we only compare plausible pairs.
    buckets: dict[str, list[int]] = {}
    for idx, posting in enumerate(postings):
        company = normalise_company(posting.company)
        token = company.split()[0] if company else "_"
        buckets.setdefault(token[:4], []).append(idx)

    for bucket in buckets.values():
        for i in range(len(bucket)):
            for j in range(i + 1, len(bucket)):
                a, b = postings[bucket[i]], postings[bucket[j]]
                if find(bucket[i]) == find(bucket[j]):
                    continue
                if compare(a, b).same:
                    union(bucket[i], bucket[j])

    groups: dict[int, list[Posting]] = {}
    for idx, posting in enumerate(postings):
        groups.setdefault(find(idx), []).append(posting)

    unique: list[Posting] = []
    merged = 0
    for members in groups.values():
        members.sort(key=lambda p: (len(p.description), bool(p.salary_text)), reverse=True)
        primary = members[0]
        for other in members[1:]:
            _merge_into(primary, other)
            merged += 1
        unique.append(primary)
    return unique, merged
