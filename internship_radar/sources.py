"""Job sources. Each fetcher returns normalised Postings plus a SourceStatus.

Design rules:
  * a source that fails never kills the run: it is reported as failed and the
    rest of the digest still gets built;
  * a source that needs credentials but has none is reported as *skipped*, not
    as failed, so the digest can say "Adzuna: no key configured";
  * no scraping. Every fetcher hits a documented public JSON endpoint.
"""

from __future__ import annotations

import os
import time
from typing import Callable, Iterable

import httpx

from .models import Posting, SourceStatus, parse_date, strip_html

USER_AGENT = "internship-radar/1.0 (+https://github.com/AhmedMarzouk-AI/internship-radar)"
TIMEOUT = httpx.Timeout(20.0, connect=10.0)

# Words we send to keyword-search sources so we get relevant rows back rather
# than 20 pages of unrelated listings.
QUERIES = [
    "machine learning intern",
    "data science intern",
    "artificial intelligence intern",
    "computer vision intern",
    "NLP intern",
    "deep learning internship",
]


def _get_json(url: str, params: dict | None = None, retries: int = 2) -> tuple[object, str]:
    """GET a JSON document. Returns (payload, error_note). Never raises."""
    last = ""
    for attempt in range(retries + 1):
        try:
            with httpx.Client(timeout=TIMEOUT, headers={"User-Agent": USER_AGENT},
                              follow_redirects=True) as client:
                resp = client.get(url, params=params)
            if resp.status_code == 429:
                last = "rate limited (HTTP 429)"
                time.sleep(2 + attempt * 3)
                continue
            if resp.status_code >= 400:
                return None, f"HTTP {resp.status_code}"
            return resp.json(), ""
        except Exception as exc:                      # noqa: BLE001 - reported, not raised
            last = f"{type(exc).__name__}: {exc}"[:200]
            time.sleep(1 + attempt)
    return None, last or "unknown error"


# --------------------------------------------------------------------------- #
# Remotive - public remote-job feed, no key required
# --------------------------------------------------------------------------- #

def parse_remotive(payload: dict) -> list[Posting]:
    out: list[Posting] = []
    for job in payload.get("jobs", []) or []:
        out.append(Posting(
            source="remotive",
            source_id=str(job.get("id", "")),
            title=(job.get("title") or "").strip(),
            company=(job.get("company_name") or "").strip(),
            url=(job.get("url") or "").strip(),
            location=(job.get("candidate_required_location") or "").strip(),
            remote=True,                       # the whole board is remote
            posted_at=parse_date(job.get("publication_date")),
            salary_text=(job.get("salary") or "").strip(),
            description=strip_html(job.get("description") or ""),
            tags=[t for t in (job.get("tags") or []) if isinstance(t, str)],
            job_type=(job.get("job_type") or "").replace("_", " ").strip(),
        ))
    return out


def fetch_remotive(limit: int = 300) -> tuple[list[Posting], SourceStatus]:
    started = time.time()
    status = SourceStatus(name="remotive")
    payload, err = _get_json("https://remotive.com/api/remote-jobs", {"limit": limit})
    status.elapsed_ms = int((time.time() - started) * 1000)
    if payload is None:
        status.note = err
        return [], status
    postings = parse_remotive(payload)          # type: ignore[arg-type]
    status.ok, status.fetched = True, len(postings)
    status.note = f"{payload.get('total-job-count', len(postings))} live postings on the board"  # type: ignore[union-attr]
    return postings, status


# --------------------------------------------------------------------------- #
# Arbeitnow - public job board API, no key required, paginated
# --------------------------------------------------------------------------- #

def parse_arbeitnow(payload: dict) -> list[Posting]:
    out: list[Posting] = []
    for job in payload.get("data", []) or []:
        out.append(Posting(
            source="arbeitnow",
            source_id=(job.get("slug") or job.get("url") or "").strip(),
            title=(job.get("title") or "").strip(),
            company=(job.get("company_name") or "").strip(),
            url=(job.get("url") or "").strip(),
            location=(job.get("location") or "").strip(),
            remote=bool(job.get("remote")),
            posted_at=parse_date(job.get("created_at")),
            description=strip_html(job.get("description") or ""),
            tags=[t for t in (job.get("tags") or []) if isinstance(t, str)],
            job_type=", ".join(t for t in (job.get("job_types") or []) if isinstance(t, str)),
        ))
    return out


def fetch_arbeitnow(pages: int = 4) -> tuple[list[Posting], SourceStatus]:
    started = time.time()
    status = SourceStatus(name="arbeitnow")
    postings: list[Posting] = []
    errors: list[str] = []
    for page in range(1, pages + 1):
        payload, err = _get_json("https://www.arbeitnow.com/api/job-board-api", {"page": page})
        if payload is None:
            errors.append(f"page {page}: {err}")
            break
        page_rows = parse_arbeitnow(payload)     # type: ignore[arg-type]
        postings.extend(page_rows)
        if not page_rows:
            break
    status.elapsed_ms = int((time.time() - started) * 1000)
    if not postings:
        status.note = "; ".join(errors) or "no rows returned"
        return [], status
    status.ok, status.fetched = True, len(postings)
    status.note = f"{pages} pages" + (f"; {len(errors)} failed" if errors else "")
    return postings, status


# --------------------------------------------------------------------------- #
# Adzuna - the only source that needs credentials (free developer key)
# --------------------------------------------------------------------------- #

def adzuna_credentials() -> tuple[str, str] | None:
    app_id = os.environ.get("ADZUNA_APP_ID", "").strip()
    app_key = os.environ.get("ADZUNA_APP_KEY", "").strip()
    if app_id and app_key:
        return app_id, app_key
    return None


def parse_adzuna(payload: dict) -> list[Posting]:
    out: list[Posting] = []
    for job in payload.get("results", []) or []:
        company = (job.get("company") or {}).get("display_name", "")
        location = (job.get("location") or {}).get("display_name", "")
        out.append(Posting(
            source="adzuna",
            source_id=str(job.get("id", "")),
            title=(job.get("title") or "").strip(),
            company=company.strip(),
            url=(job.get("redirect_url") or "").strip(),
            location=location.strip(),
            remote="remote" in (job.get("title", "") + location).lower(),
            posted_at=parse_date(job.get("created")),
            salary_text=_adzuna_salary(job),
            description=strip_html(job.get("description") or ""),
            tags=[job.get("category", {}).get("label", "")] if job.get("category") else [],
            job_type=(job.get("contract_time") or job.get("contract_type") or "").replace("_", " "),
        ))
    return out


def _adzuna_salary(job: dict) -> str:
    lo, hi = job.get("salary_min"), job.get("salary_max")
    if not lo and not hi:
        return ""
    guess = job.get("salary_is_predicted")
    cur = "EGP" if "eg" in str(job.get("__country", "eg")) else ""
    parts = [f"{int(v):,}" for v in (lo, hi) if v]
    text = " - ".join(parts)
    if text:
        text = f"{cur} {text}".strip()
        if str(guess) == "1":
            text += " (predicted)"
    return text


def fetch_adzuna(countries: Iterable[str] = ("eg", "gb"),
                 results_per_page: int = 50) -> tuple[list[Posting], SourceStatus]:
    started = time.time()
    status = SourceStatus(name="adzuna")
    creds = adzuna_credentials()
    if creds is None:
        status.skipped = True
        status.note = ("no credentials: set ADZUNA_APP_ID and ADZUNA_APP_KEY "
                       "(free key at https://developer.adzuna.com/)")
        return [], status
    app_id, app_key = creds
    postings: list[Posting] = []
    errors: list[str] = []
    for country in countries:
        for query in QUERIES:
            url = f"https://api.adzuna.com/v1/api/jobs/{country}/search/1"
            payload, err = _get_json(url, {
                "app_id": app_id, "app_key": app_key,
                "results_per_page": results_per_page,
                "what": query, "content-type": "application/json",
            })
            if payload is None:
                errors.append(f"{country}/{query}: {err}")
                continue
            rows = parse_adzuna(payload)         # type: ignore[arg-type]
            for row in rows:
                row.tags = [t for t in row.tags if t]
            postings.extend(rows)
    status.elapsed_ms = int((time.time() - started) * 1000)
    if not postings:
        status.note = "; ".join(errors[:3]) or "no rows returned"
        return [], status
    status.ok, status.fetched = True, len(postings)
    status.note = f"countries={','.join(countries)}" + (f"; {len(errors)} query errors" if errors else "")
    return postings, status


# --------------------------------------------------------------------------- #
# Jobicy - public remote-job API, no key required, industry filters
# --------------------------------------------------------------------------- #

def parse_jobicy(payload: dict) -> list[Posting]:
    out: list[Posting] = []
    for job in payload.get("jobs", []) or []:
        salary = ""
        lo, hi = job.get("annualSalaryMin"), job.get("annualSalaryMax")
        if lo or hi:
            cur = job.get("salaryCurrency") or "USD"
            salary = f"{cur} {lo or ''}-{hi or ''}".replace("--", "-").strip(" -")
        out.append(Posting(
            source="jobicy",
            source_id=str(job.get("id", "")),
            title=(job.get("jobTitle") or "").strip(),
            company=(job.get("companyName") or "").strip(),
            url=(job.get("url") or "").strip(),
            location=(job.get("jobGeo") or "").strip(),
            remote=True,
            posted_at=parse_date(job.get("pubDate")),
            salary_text=salary,
            description=strip_html(job.get("jobDescription") or job.get("jobExcerpt") or ""),
            tags=[t for t in (job.get("jobIndustry") or []) if isinstance(t, str)]
                 + [t for t in (job.get("jobType") or []) if isinstance(t, str)],
            job_type=", ".join(t for t in (job.get("jobType") or []) if isinstance(t, str)),
        ))
    return out


def fetch_jobicy(count: int = 100) -> tuple[list[Posting], SourceStatus]:
    started = time.time()
    status = SourceStatus(name="jobicy")
    postings: list[Posting] = []
    errors: list[str] = []
    seen_ids: set[str] = set()
    for industry in ("data-science", "engineering"):
        payload, err = _get_json("https://jobicy.com/api/v2/remote-jobs",
                                 {"count": count, "industry": industry})
        if payload is None:
            errors.append(f"{industry}: {err}")
            continue
        for row in parse_jobicy(payload):            # type: ignore[arg-type]
            if row.source_id and row.source_id in seen_ids:
                continue
            seen_ids.add(row.source_id)
            postings.append(row)
    status.elapsed_ms = int((time.time() - started) * 1000)
    if not postings:
        status.note = "; ".join(errors) or "no rows returned"
        return [], status
    status.ok, status.fetched = True, len(postings)
    status.note = "industries=data-science,engineering" + (f"; {len(errors)} errors" if errors else "")
    return postings, status


# --------------------------------------------------------------------------- #
# Himalayas - public remote-job API, no key required, paginated by offset
# --------------------------------------------------------------------------- #

def parse_himalayas(payload: dict) -> list[Posting]:
    out: list[Posting] = []
    for job in payload.get("jobs", []) or []:
        salary = ""
        lo, hi = job.get("minSalary"), job.get("maxSalary")
        if lo or hi:
            cur = job.get("currency") or ""
            period = job.get("salaryPeriod") or ""
            salary = f"{cur} {lo or ''}-{hi or ''} {period}".replace("--", "-").strip()
        restrictions = job.get("locationRestrictions") or []
        out.append(Posting(
            source="himalayas",
            source_id=str(job.get("guid") or job.get("applicationLink") or job.get("title")),
            title=(job.get("title") or "").strip(),
            company=(job.get("companyName") or "").strip(),
            url=(job.get("applicationLink") or job.get("guid") or "").strip(),
            location=", ".join(restrictions) if restrictions else "Worldwide",
            remote=True,
            posted_at=parse_date(job.get("pubDate") or job.get("updatedAt")),
            salary_text=salary,
            description=strip_html(job.get("description") or job.get("excerpt") or ""),
            tags=[t for t in (job.get("seniority") or []) if isinstance(t, str)]
                 + [t for t in (job.get("employmentType") or []) if isinstance(t, str)],
            job_type=", ".join(t for t in (job.get("employmentType") or []) if isinstance(t, str)),
        ))
    return out


def fetch_himalayas(pages: int = 3, limit: int = 50) -> tuple[list[Posting], SourceStatus]:
    started = time.time()
    status = SourceStatus(name="himalayas")
    postings: list[Posting] = []
    errors: list[str] = []
    for page in range(pages):
        payload, err = _get_json("https://himalayas.app/jobs/api",
                                 {"limit": limit, "offset": page * limit})
        if payload is None:
            errors.append(f"offset {page * limit}: {err}")
            break
        rows = parse_himalayas(payload)              # type: ignore[arg-type]
        if not rows:
            break
        postings.extend(rows)
    status.elapsed_ms = int((time.time() - started) * 1000)
    if not postings:
        status.note = "; ".join(errors) or "no rows returned"
        return [], status
    status.ok, status.fetched = True, len(postings)
    status.note = f"{pages} pages" + (f"; {len(errors)} failed" if errors else "")
    return postings, status


SOURCES: dict[str, Callable[..., tuple[list[Posting], SourceStatus]]] = {
    "remotive": fetch_remotive,
    "arbeitnow": fetch_arbeitnow,
    "adzuna": fetch_adzuna,
    "jobicy": fetch_jobicy,
    "himalayas": fetch_himalayas,
}


def fetch_all(names: Iterable[str] | None = None) -> tuple[list[Posting], list[SourceStatus]]:
    """Run every enabled source. A failing source is reported, never fatal."""
    wanted = list(names) if names else list(SOURCES)
    postings: list[Posting] = []
    statuses: list[SourceStatus] = []
    for name in wanted:
        fetcher = SOURCES.get(name)
        if fetcher is None:
            statuses.append(SourceStatus(name=name, note="unknown source"))
            continue
        try:
            rows, status = fetcher()
        except Exception as exc:                     # noqa: BLE001 - defensive
            rows, status = [], SourceStatus(name=name, note=f"crashed: {type(exc).__name__}: {exc}"[:200])
        postings.extend(rows)
        statuses.append(status)
    return postings, statuses
