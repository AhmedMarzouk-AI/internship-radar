from internship_radar.filters import evaluate
from internship_radar.models import Posting


def make(title, company="Acme", location="", remote=None, description="", tags=None):
    return Posting(source="test", source_id=title, title=title, company=company,
                   url=f"https://example.com/{abs(hash(title))}", location=location,
                   remote=remote, description=description, tags=tags or [])


def test_machine_learning_intern_remote_is_kept():
    verdict = evaluate(make("Machine Learning Intern", location="Worldwide", remote=True))
    assert verdict.passed
    assert verdict.role_tier == "strong"
    assert verdict.early_career


def test_senior_role_is_dropped():
    verdict = evaluate(make("Senior Machine Learning Engineer", location="Worldwide", remote=True))
    assert not verdict.passed
    assert "senior-only" in verdict.reasons


def test_lead_and_principal_are_dropped():
    for title in ("Lead Data Scientist", "Principal ML Engineer", "Staff NLP Engineer"):
        assert not evaluate(make(title, location="Worldwide", remote=True)).passed, title


def test_hr_role_is_dropped_even_if_the_description_mentions_ai():
    posting = make("Working Student People & Talent", location="Munich",
                   description="You will support our AI and machine learning team with hiring.")
    assert not evaluate(posting).passed


def test_offsite_job_in_another_country_is_dropped():
    assert not evaluate(make("Data Science Intern", location="Austin, USA", remote=False)).passed


def test_us_remote_role_is_dropped_unless_worldwide():
    us_only = make("Data Science Intern", location="USA", remote=True)
    assert not evaluate(us_only).passed
    worldwide = make("Data Science Intern", location="Worldwide", remote=True)
    assert evaluate(worldwide).passed


def test_egypt_onsite_role_is_kept():
    verdict = evaluate(make("AI Engineer", location="Cairo, Egypt", remote=False))
    assert verdict.passed
    assert verdict.location_tier == "egypt"


def test_unpaid_internship_is_flagged_but_still_kept():
    posting = make("Machine Learning Intern", location="Worldwide", remote=True,
                   description="This is an unpaid internship for course credit.")
    verdict = evaluate(posting)
    assert verdict.passed
    assert posting.is_paid is False


def test_pay_is_unknown_when_the_source_says_nothing():
    posting = make("Machine Learning Intern", location="Worldwide", remote=True,
                   description="Work on models with the team.")
    evaluate(posting)
    assert posting.is_paid is None


def test_short_tokens_do_not_match_inside_words():
    # "html" must not look like "ml", "email marketing" must not look like "ai"
    assert not evaluate(make("HTML Developer", location="Worldwide", remote=True)).passed
    assert not evaluate(make("Email Marketing Specialist", location="Worldwide", remote=True)).passed
