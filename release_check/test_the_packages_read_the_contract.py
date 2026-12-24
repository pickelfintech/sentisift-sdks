"""Every package names the contract's own shape, and no document teaches an answer the API does not send.

The field-for-field tests stand with each package (python/tests/test_contract.py, mcp/tests/test_contract.py,
node/tests/contract.test.ts). These hold what lies between them: the samples and the stamps come from the copy, and a
README, an example or a docstring names no word of the answer that ended on 25 May 2026. No test here reaches the
network.
"""
import json
import re
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "contract"))

import check_contract  # noqa: E402
import contract_shape  # noqa: E402

COPY = (REPO / "contract" / "openapi.json").read_bytes()
SPEC = json.loads(COPY)
STAMP = contract_shape.stamp(SPEC)
#: What the old answer was read by. A changelog tells history, and "Upgrading from 0.1.x" names the old beside the new.
ENDED = re.compile(r"\bthreshold\b|next_run_at|seconds_until_next_run|polling_interval_seconds"
                   r"|status[^\n]{0,24}[\"'`](?:buffered|processed)[\"'`]|[\"'`](?:buffered|processed)[\"'`][^\n]{0,12}status")
UPGRADING = re.compile(r"## Upgrading from 0\.1\.x\n.*?(?=\n## )", re.S)


def test_the_copy_carries_its_own_stamp_and_the_samples_are_the_copys():
    assert SPEC["info"][contract_shape.STAMP_KEY] == STAMP
    assert json.loads((REPO / "contract" / "samples.json").read_text(encoding="utf-8")) == contract_shape.answers(SPEC), (
        "run: python contract/contract_shape.py samples contract/openapi.json > contract/samples.json")


@pytest.mark.parametrize("path", ["python/src/sentisift/_models.py", "node/src/version.ts"])
def test_each_package_names_the_shape_it_reads(path):
    named = re.findall(r'CONTRACT_SHAPE = "([0-9a-f]+)"', (REPO / path).read_text(encoding="utf-8"))
    assert named == [STAMP], path


def _taught():
    """Every file a person or an agent learns the packages from, tests and history left out."""
    found = [REPO / "README.md", REPO / "OVERVIEW.md"]
    for package in ("python", "mcp", "node"):
        found += [REPO / package / "README.md", *(REPO / package).glob("examples/*"), *(REPO / package).glob("src/**/*.py"),
                  *(REPO / package).glob("src/**/*.ts")]
    return [path for path in found if path.is_file() and "egg-info" not in str(path)]


def ended_words(text):
    """The lines that teach the ended answer. A deprecated member says so on its line or in the lines above it."""
    lines = UPGRADING.sub("", text).splitlines()
    return [line.strip() for at, line in enumerate(lines)
            if ENDED.search(line) and "eprecated" not in "\n".join(lines[max(0, at - 6):at + 3])]


def test_no_document_or_docstring_teaches_the_ended_answer():
    files = _taught()
    assert len(files) >= 15, [str(path) for path in files]
    assert {str(path.relative_to(REPO)): ended_words(path.read_text(encoding="utf-8")) for path in files
            if ended_words(path.read_text(encoding="utf-8"))} == {}


def test_the_0_1_4_readme_would_have_failed_here():
    old = (REPO / "python" / "tests" / "published_0_1_4" / "README.md").read_text(encoding="utf-8")
    assert len(ended_words(old)) >= 4
    assert ended_words("# Deprecated: read delivered\nstatus == 'buffered'") == []
    assert ended_words("## Upgrading from 0.1.x\n\n`result.threshold`\n\n## Links\n") == []


def test_the_live_check_tells_a_moved_shape_from_a_moved_word_and_from_no_answer():
    assert check_contract.verdict(COPY, COPY)[0] == 0
    reworded = json.dumps({**SPEC, "info": {**SPEC["info"], "summary": "Other words"}}).encode()
    code, words = check_contract.verdict(COPY, reworded)
    assert code == 1 and "only words or other routes moved" in words and check_contract.TAKE in words
    moved = json.loads(COPY)
    moved["components"]["schemas"]["AnalyzeResponse"]["properties"]["more"] = {"type": "string"}
    code, words = check_contract.verdict(COPY, json.dumps(moved).encode())
    assert code == 1 and "a release is owed" in words
    assert check_contract.verdict(COPY, b"<html>down</html>")[0] == 2


def test_a_live_file_that_cannot_be_asked_is_said_and_passes_nothing(monkeypatch, capsys):
    def refused():
        raise OSError("no route")
    monkeypatch.setattr(check_contract, "fetch", refused)
    assert check_contract.main() == 2
    assert "nothing was compared" in capsys.readouterr().err
