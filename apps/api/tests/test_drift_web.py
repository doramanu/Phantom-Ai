import json

from fastapi.testclient import TestClient

from evals.drift.cases import DATA_DIR, load_cases
from evals.drift.web import HELP, create_app, items

CASE = {
    "id": "demo",
    "source": "https://example.test/change",
    "license": "made up for tests",
    "changes": [
        {"path": "CHANGES.md", "before": "", "after": "Limit is now 5 MB."},
        {"path": "a.md", "before": "Limit: 10 MB.", "after": ""},
    ],
    "facts": [
        {"id": "size", "text": "Limit 10.", "path": "a.md", "cited": "Limit: 10 MB.",
         "stale": None},
        {"id": "blue", "text": "Blue.", "path": "b.md", "cited": "Blue.",
         "stale": None},
    ],
}  # fmt: skip


def client(tmp_path):
    (tmp_path / "demo.json").write_text(json.dumps(CASE), encoding="utf-8")
    return TestClient(create_app(tmp_path), base_url="http://localhost")


def labels(tmp_path):
    return [f.stale for f in load_cases(tmp_path)[0].facts]


def test_page_lists_each_statement_with_the_edit_to_its_own_passage(tmp_path):
    web = client(tmp_path)
    assert "Still true" in web.get("/").text
    first, second = web.get("/api/items").json()
    assert (first["notes"], first["now"]) == ("Limit is now 5 MB.", "(removed)")
    assert second["now"] is None


def test_an_answer_is_saved_and_can_be_changed(tmp_path):
    web = client(tmp_path)
    answer = {"case": "demo", "fact": "size", "stale": False}
    assert web.post("/api/label", json=answer).status_code == 200
    assert web.post("/api/label", json=answer | {"stale": True}).status_code == 200
    assert labels(tmp_path) == [True, None]


def test_refuses_unknown_statements_other_hosts_and_plain_form_posts(tmp_path):
    web = client(tmp_path)
    answer = {"case": "demo", "fact": "nope", "stale": True}
    assert web.post("/api/label", json=answer).status_code == 404

    other = TestClient(create_app(tmp_path), base_url="http://evil.example")
    assert other.get("/api/items").status_code == 400

    body = json.dumps(answer | {"fact": "size"})
    plain = web.post("/api/label", content=body, headers={"content-type": "text/plain"})
    assert plain.status_code in (415, 422)
    assert labels(tmp_path) == [None, None]


def test_every_real_case_has_help_text():
    cases = load_cases()
    assert {c.id for c in cases} == set(HELP)
    assert len(items(DATA_DIR)) == 93
