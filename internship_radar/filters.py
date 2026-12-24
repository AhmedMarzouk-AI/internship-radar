"""The filter layer: role, seniority, location, and paid-versus-unpaid.

Everything here is deterministic and testable. The gate is deliberately loose
(it only removes postings that clearly are not for Ahmed); the ranking layer in
scoring.py does the fine-grained ordering.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .models import Posting

# --------------------------------------------------------------------------- #
# Role keywords
# --------------------------------------------------------------------------- #

# Strong: the posting is about the field he is studying.
STRONG_ROLE = [
    "machine learning", "deep learning", "computer vision", "natural language",
    "nlp", "data science", "data scientist", "artificial intelligence",
    "ai engineer", "ml engineer", "mlops", "llm", "generative ai", "neural network",
    "reinforcement learning", "speech recognition", "image processing",
    "research scientist", "applied scientist", "ai research", "ai/ml",
]

# Weak: adjacent, still worth seeing at the bottom of the digest.
WEAK_ROLE = [
    "data analyst", "data engineer", "analytics", "python", "pytorch", "tensorflow",
    "statistician", "business intelligence", "research assistant", "bioinformatics",
]

# Used only as a fallback when the title says intern/graduate/junior but the
# field appears further down the page. Multi-word phrases only: a bare "ai" or
# "ml" in a description matches far too much.
FALLBACK_ROLE = [
    "machine learning", "deep learning", "computer vision", "natural language processing",
    "data science", "data scientist", "artificial intelligence", "neural network",
    "data engineering", "mlops", "reinforcement learning", "speech recognition",
    "image processing", "computer graphics", "generative ai",
]

# Clearly a different job.
OFF_ROLE = [
    "sales", "account executive", "recruit", "talent acquisition", "nurse", "driver",
    "warehouse", "customer support", "call center", "barista", "chef", "cleaner",
    "graphic designer", "copywriter", "social media manager", "seo specialist",
    "marketing manager", "financial analyst", "accountant", "lawyer", "pharmacist",
    "talent", "human resources", "people operations", "payroll", "hr ",
]

# --------------------------------------------------------------------------- #
# Seniority
# --------------------------------------------------------------------------- #

EARLY_CAREER = [
    "intern", "internship", "trainee", "graduate program", "graduate scheme",
    "new grad", "entry level", "entry-level", "junior", "student", "working student",
    "apprentice", "0-2 years", "0–2 years", "no experience required",
]

TOO_SENIOR = [
    "senior", "sr.", "sr ", "principal", "staff ", "lead ", "head of", "director",
    "vp ", "vice president", "manager", "architect", "expert", "5+ years",
    "7+ years", "10+ years", "phd required",
]

# --------------------------------------------------------------------------- #
# Location
# --------------------------------------------------------------------------- #

EGYPT = ["egypt", "cairo", "alexandria", "giza", "tanta", "menoufia", "mansoura", "egyptian"]

# Named places only. Words like "gulf" and "arab" show up in company blurbs that
# have nothing to do with the Middle East, and they let onsite European jobs through.
MENA = ["mena", "middle east", "north africa", "saudi arabia", "united arab emirates",
        "uae", "dubai", "abu dhabi", "qatar", "jordan", "lebanon", "morocco",
        "tunisia", "algeria", "riyadh", "amman", "beirut", "casablanca", "cairo"]

WIDE_REMOTE = ["worldwide", "anywhere", "global", "remote", "emea", "africa",
               "europe", "asia", "international", "distributed"]

# Countries that show up constantly in remote feeds and are not open to him.
# A structured location field that names one foreign country means the role is
# there, not everywhere. Remote-only sources put the country in that field.
SINGLE_COUNTRY = ["usa", "u.s.", "united states", "us only", "canada", "united kingdom",
                  "uk", "england", "germany", "deutschland", "france", "netherlands",
                  "india", "australia", "singapore", "brazil", "poland", "spain",
                  "switzerland", "sweden", "ireland", "israel", "japan", "china"]

WORLDWIDE_HINTS = ["worldwide", "anywhere", "globally", "global remote", "work from anywhere",
                   "any location", "fully remote", "remote worldwide"]

# --------------------------------------------------------------------------- #
# Paid vs unpaid
# --------------------------------------------------------------------------- #

UNPAID_SIGNALS = [
    "unpaid", "no stipend", "without stipend", "not paid", "volunteer",
    "for credit only", "academic credit only", "no compensation",
    "equity only", "commission only", "expenses only",
]

PAID_SIGNALS = [
    "stipend", "paid internship", "paid position", "competitive salary",
    "monthly salary", "salary", "compensation", "egp", "usd", "$",
    "per hour", "/hour", "per month", "bonus",
]


@dataclass
class Verdict:
    passed: bool
    role_tier: str          # "strong" | "weak" | "none"
    early_career: bool
    too_senior: bool
    location_tier: str      # "egypt" | "mena" | "remote" | "other"
    reasons: list[str]


_PATTERN_CACHE: dict[str, re.Pattern[str]] = {}


def _pattern(needle: str) -> re.Pattern[str]:
    """Word-boundary match, so 'ml' does not fire inside 'html' and 'ai' not inside 'email'.

    Multi-word needles allow any run of whitespace between their words, and the
    needle is stripped first: a trailing space inside the lookahead would
    otherwise require the match to be followed by a non-letter, which never
    happens after "lead " in "lead data scientist".
    """
    key = needle.strip().lower()
    pat = _PATTERN_CACHE.get(key)
    if pat is None:
        body = r"\s+".join(re.escape(word) for word in key.split())
        pat = re.compile(r"(?<![a-z0-9])" + body + r"(?![a-z0-9])")
        _PATTERN_CACHE[key] = pat
    return pat


def _hits(blob: str, needles: list[str]) -> list[str]:
    return [n for n in needles if _pattern(n).search(blob)]


def detect_paid(posting: Posting) -> tuple[bool | None, str]:
    """Return (is_paid, evidence). None means the posting does not say."""
    blob = posting.blob()
    unpaid = _hits(blob, UNPAID_SIGNALS)
    if unpaid:
        return False, f"unpaid signal: {unpaid[0]!r}"
    if posting.salary_text:
        return True, f"salary listed: {posting.salary_text}"
    paid = _hits(blob, PAID_SIGNALS)
    if paid:
        return True, f"pay signal: {paid[0]!r}"
    return None, "source does not state pay"


def location_tier(posting: Posting) -> str:
    place = posting.location.lower()
    blob = f"{place} {posting.title} {posting.description[:1200]}".lower()

    if _hits(blob, EGYPT):
        return "egypt"
    # MENA words like "gulf" and "arab" appear in unrelated company blurbs, so
    # they only count in the location field or the opening of the description.
    if _hits(place, MENA) or _hits(posting.description[:300].lower(), MENA):
        return "mena"

    # "fully remote" in a description does not mean the role is open worldwide:
    # only the structured location field can override a named country.
    worldwide = bool(_hits(place, ["worldwide", "anywhere", "any location", "global"]))
    if _hits(place, SINGLE_COUNTRY) and not worldwide:
        return "other"

    if posting.remote or _hits(blob, WIDE_REMOTE):
        return "remote"
    return "other"


def evaluate(posting: Posting) -> Verdict:
    """Gate a posting.

    The title decides whether the job is in his field. The description is only
    allowed to add a role keyword when the title already says intern, graduate
    or junior, which keeps "Software Engineer Intern" at an ML company while
    dropping "Payroll Manager" whose description happens to say "data".
    """
    title_blob = f"{posting.title} {posting.job_type} {' '.join(posting.tags)}".lower()
    desc_head = posting.description[:400].lower()
    reasons: list[str] = []

    strong = _hits(title_blob, STRONG_ROLE)
    weak = _hits(title_blob, WEAK_ROLE)
    early = bool(_hits(title_blob, EARLY_CAREER))
    senior = bool(_hits(title_blob, TOO_SENIOR))
    off = _hits(title_blob, OFF_ROLE)

    if not strong and not weak and early:
        # an intern/graduate role whose field only shows in the description
        strong = _hits(desc_head, FALLBACK_ROLE)

    role_tier = "strong" if strong else ("weak" if weak else "none")
    if strong:
        reasons.append(f"role: {strong[0]}")
    elif weak:
        reasons.append(f"adjacent role: {weak[0]}")
    if early:
        reasons.append("early-career title")
    if senior:
        reasons.append("senior title")

    loc = location_tier(posting)
    reasons.append(f"location: {loc}")

    passed = True
    if role_tier == "none":
        passed = False
        reasons.append("no AI/ML/DS role in the title")
    if off:
        passed = False
        reasons.append(f"off-field title: {off[0]}")
    if senior and not early:
        passed = False
        reasons.append("senior-only")
    if loc == "other":
        passed = False
        reasons.append("not open to Egypt or remote")

    posting.is_paid, posting.paid_evidence = detect_paid(posting)
    if posting.is_paid is False:
        reasons.append("unpaid")

    return Verdict(passed=passed, role_tier=role_tier, early_career=early,
                   too_senior=senior, location_tier=loc, reasons=reasons)


def apply_filter(postings: list[Posting]) -> tuple[list[Posting], list[Posting]]:
    """Split into (kept, dropped). Both sides keep their reasons for the log."""
    kept, dropped = [], []
    for posting in postings:
        verdict = evaluate(posting)
        posting.reasons = verdict.reasons
        (kept if verdict.passed else dropped).append(posting)
    return kept, dropped
