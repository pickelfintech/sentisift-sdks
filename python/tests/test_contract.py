"""The client reads the API's own contract, field for field.

sentisift 0.1.4 refused every 200 answer of analyze and get_results from 25 May 2026: the API's answer had
moved, and this package's tests fed its models bodies written by hand in April. These read
``contract/openapi.json``, the copy of https://sentisift.com/openapi.json, and nothing written by hand:

  * the smallest and the fullest answer the contract allows go through the client and read back whole;
  * every model an answer uses has the contract's fields and its required list, in both directions;
  * the two blocks of the 0.1.4 README run unchanged and take the right branch;
  * the 0.1.4 models still refuse those answers, so this file would have caught the incident.
"""
from __future__ import annotations

import importlib.util
import json
import re
import runpy
import sys
import warnings
from pathlib import Path
from typing import Any, Dict, List

import httpx
import pytest
import respx
from pydantic import BaseModel, ValidationError

import sentisift
from sentisift import (
    AnalyzeResponse,
    BufferedResponse,
    ProcessedResponse,
    SentiSift,
    SentiSiftError,
    SentiSiftNotFoundError,
    SentiSiftResponseError,
    SentiSiftServerError,
)
from sentisift import _client as client_module
from sentisift import _models as models

HERE = Path(__file__).resolve().parent
CONTRACT = HERE.parents[1] / "contract"
sys.path.insert(0, str(CONTRACT))
import contract_shape  # noqa: E402

SPEC = json.loads((CONTRACT / "openapi.json").read_text(encoding="utf-8"))
SCHEMAS = SPEC["components"]["schemas"]
SAMPLES = contract_shape.answers(SPEC)
URL = "https://example.com/article-123"
BATCH = [{"text": "Hi", "author": "alice", "time": "2026-04-18T10:00:00"}]
#: Each contract schema an answer or a request carries, and the model that reads it.
READ_BY = {
    "AnalyzeResponse": models.AnalyzeResponse,
    "ProcessedComment": models.ProcessedComment,
    "Moderation": models.Moderation,
    "ModerationAdvanced": models.ModerationAdvanced,
    "Intelligence": models.Intelligence,
    "VoteUpdates": models.VoteUpdates,
    "Comment": models.Comment,
    "ArticleMetadata": models.ArticleMetadata,
}


def _answers(path: str, *bodies: Dict[str, Any], status: int = 200) -> respx.Route:
    method = respx.post if path.endswith("analyze") else respx.get
    return method(f"https://api.sentisift.com{path}").mock(
        side_effect=[httpx.Response(status, json=body) for body in bodies]
    )


def _nothing_untyped(value: Any, at: str = "answer") -> List[str]:
    """Every place where a field landed in ``model_extra``, so no model named it."""
    found: List[str] = []
    if isinstance(value, BaseModel):
        found += [f"{at}.{name}" for name in (value.model_extra or {})]
        for name in type(value).model_fields:
            found += _nothing_untyped(getattr(value, name), f"{at}.{name}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            found += _nothing_untyped(item, f"{at}[{index}]")
    return found


@pytest.mark.parametrize("name", ["smallest", "fullest"])
@pytest.mark.parametrize("path", ["/api/v1/analyze", "/api/v1/results"])
@respx.mock
def test_each_answer_the_contract_allows_reads_back_whole(client: SentiSift, path: str, name: str) -> None:
    body = SAMPLES[name]
    _answers(path, body)
    result = (
        client.analyze(article_url=URL, comments=BATCH)
        if path.endswith("analyze")
        else client.get_results(article_url=URL)
    )
    assert result.model_dump(mode="json", exclude_unset=True) == body
    assert _nothing_untyped(result) == []
    assert result.delivered is (name == "fullest")


@pytest.mark.parametrize("name", sorted(READ_BY))
def test_each_model_has_the_contracts_fields_and_its_required_list(name: str) -> None:
    fields = READ_BY[name].model_fields
    schema = SCHEMAS[name]
    assert set(fields) == set(schema["properties"]), name
    required = {field for field, info in fields.items() if info.is_required()}
    assert required == set(schema.get("required", [])), name


def test_no_schema_of_an_answer_goes_without_a_model() -> None:
    def named(node: Any) -> List[str]:
        if isinstance(node, dict):
            here = [node["$ref"].rsplit("/", 1)[1]] if "$ref" in node else []
            return here + [one for value in node.values() for one in named(value)]
        return [one for item in node for one in named(item)] if isinstance(node, list) else []

    reached, waiting = set(), ["AnalyzeResponse", "AnalyzeRequest"]
    while waiting:
        one = waiting.pop()
        if one not in reached:
            reached.add(one)
            waiting += named(SCHEMAS[one])
    assert reached - {"AnalyzeRequest"} == set(READ_BY)


def test_the_package_names_the_shape_it_reads() -> None:
    assert sentisift.CONTRACT_SHAPE == SPEC["info"]["x-answer-shape"] == contract_shape.stamp(SPEC)


# -- code written for 0.1.x ---------------------------------------------------------------------


def _published_models() -> Any:
    spec = importlib.util.spec_from_file_location("published_models", HERE / "published_0_1_4" / "models.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # pydantic looks the postponed annotations up here
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("name", ["smallest", "fullest"])
def test_the_published_0_1_4_refuses_both_answers(name: str) -> None:
    published = _published_models()
    assert "status" not in SAMPLES[name]
    # What 0.1.4's client did with an answer whose status was not "buffered".
    with pytest.raises(ValidationError) as refused:
        published.ProcessedResponse.model_validate(SAMPLES[name])
    assert ("status",) in [error["loc"] for error in refused.value.errors()]


def _readme_blocks() -> List[str]:
    text = (HERE / "published_0_1_4" / "README.md").read_text(encoding="utf-8")
    blocks = re.findall(r"```python\n(.*?)```", text, re.S)
    return [one for one in blocks if "result.status" in one or "isinstance(result" in one]


@pytest.mark.parametrize("name", ["smallest", "fullest"])
@respx.mock
def test_the_0_1_4_readmes_blocks_run_unchanged(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    monkeypatch.setenv("SENTISIFT_API_KEY", "sk_sentisift_test_fixture")
    quickstart, handling = _readme_blocks()
    _answers("/api/v1/analyze", SAMPLES[name])
    with warnings.catch_warnings(record=True) as said:
        warnings.simplefilter("always")
        exec(compile(quickstart, "README.md", "exec"), {"__name__": "readme"})
    printed = capsys.readouterr().out
    assert ("Balance:" in printed) is (name == "fullest")
    assert ("Buffered 0/None comments" in printed) is (name == "smallest")
    assert {str(one.message).split(":")[0].split(" is ")[0] for one in said} >= {"article_text, title", "result.status"}
    assert all(one.category is DeprecationWarning and one.filename == "README.md" for one in said), "at the caller's line"

    class Answers:
        @staticmethod
        def analyze(**_: Any) -> AnalyzeResponse:
            return models.read_answer(SAMPLES[name])

    drawn: List[Any] = []
    exec(
        compile(handling, "README.md", "exec"),
        {"client": Answers, "render": lambda *shown, **more: drawn.append((shown, more))},
    )
    assert len(drawn) == len(SAMPLES[name]["comments"])
    assert ("Mood:" in capsys.readouterr().out) is (name == "fullest")


def test_the_old_classes_never_both_match_and_the_old_counters_read_the_summary() -> None:
    empty, full = models.read_answer(SAMPLES["smallest"]), models.read_answer(SAMPLES["fullest"])
    assert isinstance(empty, BufferedResponse) and not isinstance(empty, ProcessedResponse)
    assert isinstance(full, ProcessedResponse) and not isinstance(full, BufferedResponse)
    assert isinstance(empty, AnalyzeResponse) and isinstance(full, AnalyzeResponse)
    summary = {
        "total_comments": 3,
        "approved_comments": 2,
        "sentiment_distribution": {"Positive": 2},
        "languages": {"en": 3},
    }
    counted = models.read_answer({**SAMPLES["fullest"], "summary": summary})
    for name, value in summary.items():
        with pytest.warns(DeprecationWarning, match=name):
            assert getattr(counted, name) == value
        with pytest.warns(DeprecationWarning):
            assert getattr(empty, name) is None
    with pytest.warns(DeprecationWarning):
        assert empty.threshold is None


@pytest.mark.parametrize(
    "more, delivered",
    [
        ({}, False),
        ({"intelligence": {"omega_ratio": 0.2}}, True),
        ({"influence_comments": SAMPLES["fullest"]["influence_comments"]}, True),
        ({"moderation": {**SAMPLES["smallest"]["moderation"], "total_analyzed": 3, "total_removed": 3}}, True),
        ({"buffered_count": 4}, False),
    ],
)
def test_delivered_says_whether_a_result_arrived(more: Dict[str, Any], delivered: bool) -> None:
    assert models.read_answer({**SAMPLES["smallest"], **more}).delivered is delivered


@pytest.mark.parametrize("name, says", [("smallest", "2 comments wait. Run this again in"), ("fullest", "delivered 1 comments")])
@respx.mock
def test_the_quickstart_example_runs(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], name: str, says: str
) -> None:
    monkeypatch.setenv("SENTISIFT_API_KEY", "sk_sentisift_test_fixture")
    _answers("/api/v1/analyze", {**SAMPLES[name], "buffered_count": 2})
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        runpy.run_path(str(HERE.parent / "examples" / "quickstart.py"), run_name="__main__")
    assert says in capsys.readouterr().out


# -- the client's own roads ---------------------------------------------------------------------


@respx.mock
def test_waiting_follows_the_servers_clock_and_returns_the_first_delivery(
    monkeypatch: pytest.MonkeyPatch, client: SentiSift
) -> None:
    slept: List[float] = []
    monkeypatch.setattr(client_module.time, "sleep", slept.append)
    waiting = {**SAMPLES["smallest"], "buffered_count": 1}
    route = _answers(
        "/api/v1/analyze",
        {**waiting, "seconds_until_next_processing": 42},
        {**waiting, "seconds_until_next_processing": 0},
        SAMPLES["fullest"],
    )
    result = client.wait_for_results(article_url=URL, comments=iter(BATCH))
    assert result.delivered and route.call_count == 3
    assert slept == [42.0, 1.0]
    assert [len(json.loads(call.request.content)["comments"]) for call in route.calls] == [1, 1, 1]


@respx.mock
def test_waiting_stops_at_its_end_and_at_once_when_the_queue_cannot_move(
    monkeypatch: pytest.MonkeyPatch, client: SentiSift
) -> None:
    monkeypatch.setattr(client_module.time, "sleep", lambda _: None)
    waiting = {**SAMPLES["smallest"], "buffered_count": 5, "seconds_until_next_processing": 900}
    _answers("/api/v1/analyze", waiting)
    with pytest.raises(TimeoutError, match="5 comments wait, and the next window is in 900 seconds"):
        client.wait_for_results(article_url=URL, comments=BATCH, max_wait_seconds=0)
    route = _answers("/api/v1/analyze", {**waiting, "message": "Insufficient comment balance: top up."})
    with pytest.raises(SentiSiftError, match="Insufficient comment balance"):
        client.wait_for_results(article_url=URL, comments=BATCH)
    assert route.call_count == 2, "one call for each of the two waits"


@respx.mock
def test_an_answer_nobody_can_read_says_which_field_and_what_to_do(client: SentiSift) -> None:
    body = {key: value for key, value in SAMPLES["smallest"].items() if key != "message"}
    _answers("/api/v1/analyze", {**body, "request_id": "req-9"})
    with pytest.raises(SentiSiftResponseError) as unread:
        client.analyze(article_url=URL, comments=BATCH)
    said = str(unread.value)
    assert "message: Field required" in said and "Upgrade sentisift" in said
    assert unread.value.request_id == "req-9" and unread.value.response_body["request_id"] == "req-9"


@respx.mock
def test_an_article_nobody_sent_is_not_found_and_old_except_lines_catch_it(client: SentiSift) -> None:
    _answers("/api/v1/results", {"status": "error", "error": "No data found for this article URL."}, status=404)
    with pytest.raises(SentiSiftServerError) as missing:
        client.get_results(article_url=URL)
    assert type(missing.value) is SentiSiftNotFoundError and missing.value.status_code == 404


@respx.mock
def test_the_base_url_comes_from_the_call_then_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SENTISIFT_BASE_URL", "http://127.0.0.1:9/")
    assert SentiSift(api_key="k")._base_url == "http://127.0.0.1:9"
    assert SentiSift(api_key="k", base_url="https://other.example/")._base_url == "https://other.example"
    monkeypatch.delenv("SENTISIFT_BASE_URL")
    assert SentiSift(api_key="k")._base_url == "https://api.sentisift.com"
