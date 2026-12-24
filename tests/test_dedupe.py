from internship_radar.dedupe import compare, dedupe, normalise_company, normalise_title
from internship_radar.models import Posting


def make(title, company, source="remotive", url=None):
    return Posting(source=source, source_id=title, title=title, company=company,
                   url=url or f"https://example.com/{source}/{abs(hash(title + company))}")


def test_normalisation_strips_legal_suffixes_and_location_noise():
    assert normalise_company("Nebius Group B.V.") == "nebius"
    assert "remote" not in normalise_title("Data Science Intern (Remote)")


def test_same_job_on_two_boards_is_one_posting():
    a = make("Data Science Intern", "Nebius", "remotive")
    b = make("Data Science Intern (Remote)", "Nebius B.V.", "jobicy")
    assert compare(a, b).same
    unique, merged = dedupe([a, b])
    assert merged == 1
    assert len(unique) == 1
    assert "jobicy" in unique[0].also_on


def test_different_roles_at_the_same_company_stay_separate():
    a = make("Machine Learning Intern", "Nebius")
    b = make("Data Science Intern", "Nebius")
    assert not compare(a, b).same
    assert len(dedupe([a, b])[0]) == 2


def test_different_companies_with_similar_titles_stay_separate():
    a = make("Machine Learning Intern", "Acme Robotics")
    b = make("Machine Learning Intern", "Zenith Analytics")
    assert not compare(a, b).same


def test_identical_urls_always_collapse():
    a = make("AI Engineer", "Acme", "remotive", url="https://x.test/job/1")
    b = make("AI Engineer", "Acme Ltd", "arbeitnow", url="https://x.test/job/1?ref=board")
    unique, merged = dedupe([a, b])
    assert merged == 1 and len(unique) == 1


def test_merging_keeps_the_richer_record():
    a = make("ML Intern", "Acme")
    b = make("ML Intern", "Acme Inc")
    a.salary_text = "$2k/month"
    b.description = "long description " * 40
    unique, _ = dedupe([a, b])
    assert unique[0].salary_text == "$2k/month"
    assert len(unique[0].description) > 100
