from internship_radar.models import Posting, RunReport, SourceStatus
from internship_radar.render import render_html, render_markdown
from internship_radar.scoring import rank


def sample():
    posting = Posting(source="jobicy", source_id="1", title="ML Intern", company="Acme",
                      url="https://j.test/1", location="Worldwide", remote=True,
                      description="machine learning internship, stipend provided", tags=["ml"])
    report = RunReport(started_at="2026-12-24T09:00:00+00:00",
                       sources=[SourceStatus(name="jobicy", ok=True, fetched=1, note="ok")],
                       fetched=1, after_filter=1, duplicates_merged=0, shown=1)
    return rank([posting]), report


def test_markdown_has_the_posting_and_the_source_table():
    postings, report = sample()
    md = render_markdown(postings, report)
    assert "ML Intern" in md
    assert "https://j.test/1" in md
    assert "| jobicy | ok | 1 |" in md


def test_html_is_standalone_and_escaped():
    postings, report = sample()
    postings[0].title = "ML <Intern>"
    page = render_html(postings, report)
    assert page.startswith("<!doctype html>")
    assert "&lt;Intern&gt;" in page
    assert "<Intern>" not in page


def test_top_limit_applies():
    postings, report = sample()
    assert postings[0].title in render_markdown(postings, report, top=1)
    assert "ML Intern" not in render_markdown(postings, report, top=0)
