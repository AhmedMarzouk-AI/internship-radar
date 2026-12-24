"""Parsers are tested against recorded payloads: no network in the test suite."""
from internship_radar.sources import parse_adzuna, parse_arbeitnow, parse_himalayas, parse_jobicy, parse_remotive


def test_remotive_payload():
    payload = {"jobs": [{"id": 1, "title": "ML Intern", "company_name": "Acme",
                         "url": "https://r.test/1", "candidate_required_location": "Worldwide",
                         "publication_date": "2026-12-20T10:00:00", "salary": "$1k",
                         "description": "<p>Build <b>models</b></p>", "tags": ["ml"],
                         "job_type": "full_time"}]}
    rows = parse_remotive(payload)
    assert len(rows) == 1
    assert rows[0].posted_at.isoformat() == "2026-12-20"
    assert "<b>" not in rows[0].description
    assert rows[0].job_type == "full time"


def test_arbeitnow_payload_uses_unix_dates():
    payload = {"data": [{"slug": "acme-ml-intern", "title": "ML Intern", "company_name": "Acme",
                         "url": "https://a.test/1", "location": "Berlin", "remote": False,
                         "created_at": 1766000000, "description": "<div>x</div>",
                         "tags": ["Data"], "job_types": ["internship"]}]}
    rows = parse_arbeitnow(payload)
    assert rows[0].posted_at.year == 2025
    assert rows[0].remote is False


def test_jobicy_payload_salary_and_geo():
    payload = {"jobs": [{"id": 9, "jobTitle": "Data Science Intern", "companyName": "Acme",
                         "url": "https://j.test/9", "jobGeo": "Anywhere",
                         "annualSalaryMin": 24000, "annualSalaryMax": 30000,
                         "salaryCurrency": "USD", "pubDate": "2026-12-22 08:00:00",
                         "jobDescription": "<p>x</p>", "jobIndustry": ["Data Science"],
                         "jobType": ["Full-Time"]}]}
    rows = parse_jobicy(payload)
    assert "USD" in rows[0].salary_text
    assert rows[0].location == "Anywhere"


def test_himalayas_payload_restrictions():
    payload = {"jobs": [{"title": "CV Intern", "companyName": "Acme", "guid": "g1",
                         "applicationLink": "https://h.test/1", "excerpt": "x",
                         "locationRestrictions": ["Worldwide"], "seniority": ["Junior"],
                         "employmentType": "Full Time", "minSalary": 1000, "maxSalary": 2000,
                         "currency": "USD", "salaryPeriod": "monthly"}]}
    rows = parse_himalayas(payload)
    assert rows[0].location == "Worldwide"
    assert "USD" in rows[0].salary_text


def test_adzuna_payload():
    payload = {"results": [{"id": 5, "title": "AI Intern", "company": {"display_name": "Acme"},
                            "location": {"display_name": "Cairo, Egypt"},
                            "redirect_url": "https://ad.test/5", "created": "2026-12-21T00:00:00Z",
                            "description": "x", "salary_min": 5000, "salary_max": 8000,
                            "category": {"label": "IT Jobs"}, "contract_time": "full_time"}]}
    rows = parse_adzuna(payload)
    assert rows[0].location == "Cairo, Egypt"
    assert "5,000" in rows[0].salary_text
