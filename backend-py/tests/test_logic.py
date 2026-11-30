"""Pure logic, ported cases from backend/graphRAG/test/graph.test.ts plus the thresholds in docs/DECISIONS.md."""

import pytest

from app import config
from app.ai import gemini, prompts
from app.ai.schemas import CheckAndExtract, CheckResult, ExplainerOutput
from app.graphrag.claims import fact_key, norm_name
from app.graphrag.communities import stable_ids
from app.graphrag.context import diff_claims, parse_context
from app.graphrag.ingest import attach_target, same_thread, story_match_score, version_claim
from app.graphrag.search import rank_and_pack, search_score
from app.graphrag.text import canonical_url, url_hash

CFG = config.RC_DEFAULTS


def test_names_and_synonyms():
    assert norm_name("President Emmanuel Macron") == "emmanuel macron"
    assert norm_name("Société Générale, S.A.") == "societe generale s a"
    assert fact_key("Earthquake in X", "fatalities") == fact_key("earthquake in x", "Death toll")
    assert fact_key("Acme", "Chief Executive") == fact_key("Acme", "CEO") == "acme::ceo"


def test_url_cleanup_and_hash():
    assert canonical_url("https://WWW.Reuters.com/a/?utm_source=x&id=2#top") == "https://reuters.com/a/?id=2"
    assert url_hash("https://www.example.com/a?utm_medium=y&fbclid=1") == url_hash("https://example.com/a")
    assert url_hash("https://example.com/a?id=1") != url_hash("https://example.com/a?id=2")


CUR = {"id": "c1", "value": "12", "as_of": "2026-11-22", "status": "current"}


@pytest.mark.parametrize(
    "known,value,as_of,disputed,want",
    [
        ([], "12", None, False, ("new", None)),
        ([CUR], " 12 ", None, False, ("same", "c1")),
        ([CUR], "30", None, True, ("dispute", "c1")),
        ([CUR], "30", "2026-11-23", False, ("supersede", "c1")),
        ([CUR], "8", "2026-11-21", False, ("older", "c1")),
    ],
)
def test_claim_versioning(known, value, as_of, disputed, want):
    assert version_claim(known, value, as_of, disputed) == want


@pytest.mark.parametrize(
    "cos,query,story,ok",
    [
        (0.8199, [], [], False),
        (0.8201, [], [], True),
        (0.8799, ["a"], ["b"], False),  # no shared entities: 0.7·cos stays under 0.82
        (0.8801, ["a"], ["b"], True),  # cosine alone is enough at 0.88
        (0.75, ["a"], ["a"], True),  # 0.525 + 0.3 = 0.825
        (0.74, ["a"], ["a"], False),  # 0.518 + 0.3 = 0.818
    ],
)
def test_story_match_thresholds(cos, query, story, ok):
    assert story_match_score(cos, query, story, CFG)[1] is ok


@pytest.mark.parametrize(
    "cos,query,story,ok",
    [
        (0.81, ["nvidia", "jensen huang"], ["nvidia", "tsmc"], True),  # same main subject, related story
        (0.79, ["nvidia"], ["nvidia"], False),  # too far apart
        (0.85, ["amd"], ["nvidia", "tsmc"], False),  # no shared main name
        (0.85, ["tsmc", "apple", "intel", "nvidia"], ["nvidia"], False),  # only the article's 4th name: not its main subject
        (0.85, ["nvidia"], ["a", "b", "c", "d", "e", "nvidia"], False),  # only a minor name of the story
        (0.95, [], ["nvidia"], False),  # no names: the first pass (cosine alone) decides
    ],
)
def test_same_thread(cos, query, story, ok):
    assert same_thread(cos, query, story, CFG) is ok


EVENTS = [{"id": "e1", "date": "2026-11-20"}, {"id": "e2", "date": "2026-11-24"}, {"id": "e3", "date": "2026-11-27"}]


@pytest.mark.parametrize(
    "day,want",
    [
        ("2026-11-28", "e3"),  # still current, after the latest event: joins it, all earlier events lead up to it
        ("2026-11-24", "e2"),  # same day
        ("2026-11-25", "e2"),  # between events: the latest one before it
        ("2026-11-19", None),  # older than the whole story: becomes its own first event
    ],
)
def test_attach_target(day, want):
    assert attach_target(EVENTS, day) == want
    assert attach_target([], day) is None


NODES = [
    {"id": "c1", "kind": "claim", "group": "k", "score": 0.9, "line": "CLAIM c1 [superseded→c3] earthquake in x :: death toll = 12 (asOf 2026-11-22) src=s1 reason=revised"},
    {"id": "c3", "kind": "claim", "group": "k", "score": 0.1, "line": "CLAIM c3 [current] earthquake in x :: death toll = 30 (asOf 2026-11-23) src=s2"},
    {"id": "e1", "kind": "event", "score": 0.5, "line": 'EVENT e1 2026-11-22 "M6.8 quake strikes X" src=s1'},
    {"id": "n1", "kind": "entity", "score": 0.01, "line": 'ENTITY n1 org "Red Cross" — ' + "x" * 400},
]


def test_packing_keeps_chains_and_budget_and_diffs():
    header = 'STORY s1 "Quake" status=moved_on updated=2026-11-24T02:10Z checked=2026-11-24T03:00Z'
    packed = rank_and_pack(header, NODES, 120)
    assert packed["nodeIds"] == ["e1", "c1", "c3"]
    assert packed["tokenEstimate"] <= 120
    for budget in range(20, 130, 5):  # a claim's versions are all in or all out
        ids = rank_and_pack(header, NODES, budget)["nodeIds"]
        assert ("c1" in ids) == ("c3" in ids)
    ctx = parse_context(packed["context"])
    changes, _ = diff_claims([{"subject": "Earthquake in X", "predicate": "deaths", "value": "12"}], ctx)
    assert changes == [{"fact": "Deaths", "oldValue": "12", "newValue": "30", "reason": "revised", "date": "2026-11-23", "citeIds": ["c3", "c1"]}]


def test_stable_community_ids():
    ids = iter(["new0", "new1"])
    got = stable_ids(
        [["a", "b", "c", "d"], ["x", "y", "z"], ["p", "q", "r"]],
        [{"id": "A", "members": ["a", "b", "c", "d"]}, {"id": "X", "members": ["x", "y", "w"]}],
        lambda: next(ids),
    )
    assert got == [{"id": "A", "changed": False}, {"id": "X", "changed": True}, {"id": "new0", "changed": True}]


def test_keyword_score():
    hit = search_score("Bank of England rates", 0.5, "Bank of England Base Interest Rate Change")
    miss = search_score("Bank of England rates", 0.5, "ICE arrest at Seattle airport")
    assert hit[1] > 0.6 and miss[1] == 0 and hit[0] > miss[0]


def test_model_output_is_truncated_and_schema_has_no_limits():
    assert len(CheckResult.model_validate({"status": "current", "summary": "x" * 999, "changes": []}).summary) == 300
    for model in (CheckAndExtract, ExplainerOutput):
        text = str(gemini.shape_only(model.model_json_schema()))
        assert "maxLength" not in text and "maxItems" not in text
    # "title" is a property name here, not schema metadata: it must survive.
    assert "title" in gemini.shape_only(CheckAndExtract.model_json_schema())["$defs"]["StoryOut"]["properties"]


def test_every_prompt_renders():
    values = dict(headline="h", publisher="p", published_at="d", url="u", claims="[]", last_updated="never", context="c", after="a", notes="n",
                  sources="s", bigger="b", summary="s", question="q", partials="p", entities="e", stories="s", changes="c")
    names = [n for n in dir(prompts) if n[-3:-1] == "_V"]
    assert len(names) == 8
    for name in names:
        assert "{" not in prompts.render(getattr(prompts, name), **values).replace("{}", "")
