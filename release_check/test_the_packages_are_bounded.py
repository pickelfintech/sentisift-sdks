"""Every dependency stops below its next major, every file names one version, and each registry is held to the source.

sentisift 0.1.3 went to PyPI asking "httpx>=0.25" and "pydantic>=2.0" alone,
and sentisift-mcp pulls it, so httpx 1.0 or pydantic 3 would break every fresh
`uvx sentisift-mcp`. These tests hold the bounds and the versions in all three
packages, and prove check_released.py fails a source its registry does not
serve. No test here reaches the network.
"""
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))

import check_released  # noqa: E402

#: Where a package's next breaking release stands: its next major, and before 1.0.0 its next minor.
_NEXT_BREAKING = re.compile(r"<\d+(\.0)*|<0\.\d+(\.0)*")


def _project(rel):
    return tomllib.loads((REPO / rel).read_text(encoding="utf-8"))["project"]


def python_bound_faults(requirements):
    """The words for every runtime requirement with no upper bound below its next breaking release."""
    faults = []
    for requirement in requirements:
        key = check_released.requirement_key(requirement)
        if key is None:
            continue
        name, specs = key
        uppers = [s for s in specs if s.startswith("<") and not s.startswith("<=")]
        if not uppers:
            faults.append(f"{name} names no upper bound, so a breaking major can reach a fresh install")
        elif not _NEXT_BREAKING.fullmatch(uppers[0]):
            faults.append(f"{name}'s bound {uppers[0]} is not below a whole major, or a minor of 0.x")
    return faults


def npm_range_is_bounded(spec):
    """True when every alternative of an npm range stops below some version."""
    for alternative in spec.split("||"):
        part = alternative.strip()
        if not part or part in ("*", "latest", "x", "X") or part.startswith(("file:", "git", "http")):
            return False
        if part.startswith(("^", "~")) or re.fullmatch(r"=?v?\d+(\.(\d+|x|X|\*))*", part):
            continue
        if re.search(r"(^|\s)<", part) and ">" in part or part.startswith("<"):
            continue
        if re.fullmatch(r"\d+(\.\d+)*\s+-\s+\d+(\.\d+)*", part):
            continue
        return False
    return True


@pytest.mark.parametrize("manifest", ["python/pyproject.toml", "mcp/pyproject.toml"])
def test_every_python_runtime_dependency_stops_below_a_major(manifest):
    assert python_bound_faults(_project(manifest)["dependencies"]) == []


def test_the_node_package_pulls_nothing_unbounded():
    manifest = json.loads((REPO / "node" / "package.json").read_text(encoding="utf-8"))
    for _field, name, spec in check_released.npm_requirements(manifest):
        assert npm_range_is_bounded(spec), f"{name}@{spec} lets a breaking major reach a fresh install"


def test_the_mcp_server_takes_the_sdk_of_this_tree_and_none_past_its_next_minor():
    """sentisift-mcp 0.1.4 asked sentisift<1, and 0.x breaks at a minor, so its pin stops there since 0.2.0."""
    keys = dict(check_released.requirement_key(r) for r in _project("mcp/pyproject.toml")["dependencies"])
    major, minor, _patch = _project("python/pyproject.toml")["version"].split(".")
    assert major == "0", "from 1.0.0 the pin stops at the next major"
    assert keys["sentisift"] == (f"<0.{int(minor) + 1}", f">=0.{minor}.0")


def test_a_check_finds_an_unbounded_requirement():
    assert python_bound_faults(["httpx>=0.25", "pydantic>=2.0,<3", "x>=1,<1.5"]) == [
        "httpx names no upper bound, so a breaking major can reach a fresh install",
        "x's bound <1.5 is not below a whole major, or a minor of 0.x",
    ]
    assert python_bound_faults(["sentisift>=0.2.0,<0.3"]) == []


@pytest.mark.parametrize("spec, bounded", [
    ("^1.2.0", True), ("~0.4.1", True), ("1.2.3", True), ("1.x", True),
    (">=1.0.0 <2.0.0", True), ("1.0.0 - 1.9.0", True),
    (">=1.0.0", False), ("*", False), ("latest", False), ("", False), ("^1.0.0 || >=3", False),
])
def test_an_npm_range_is_bounded_only_when_every_branch_stops(spec, bounded):
    assert npm_range_is_bounded(spec) is bounded


@pytest.mark.parametrize("folder, module", [("python", "sentisift"), ("mcp", "sentisift_mcp")])
def test_every_python_file_names_the_same_version(folder, module):
    version = _project(f"{folder}/pyproject.toml")["version"]
    code = (REPO / folder / "src" / module / "_version.py").read_text(encoding="utf-8")
    assert f'__version__ = "{version}"' in code
    assert f"## [{version}]" in (REPO / folder / "CHANGELOG.md").read_text(encoding="utf-8")


def test_every_node_file_names_the_same_version():
    """@sentisift/client 0.1.4 told the API it was 0.1.3: version.ts and the lock file had been left behind."""
    node = REPO / "node"
    version = json.loads((node / "package.json").read_text(encoding="utf-8"))["version"]
    lock = json.loads((node / "package-lock.json").read_text(encoding="utf-8"))
    assert (lock["version"], lock["packages"][""]["version"]) == (version, version)
    assert f'SDK_VERSION = "{version}"' in (node / "src" / "version.ts").read_text(encoding="utf-8")
    assert f"## [{version}]" in (node / "CHANGELOG.md").read_text(encoding="utf-8")


def _publish_job(name):
    text = (REPO / ".gitlab-ci.yml").read_text(encoding="utf-8")
    return re.search(rf"^{name}:\n(?:[ #\n].*\n?|\n)*", text, re.M).group(0)


@pytest.mark.parametrize("job, prefix", [
    ("sdk-python-publish", "py"), ("sdk-mcp-publish", "mcp"), ("sdk-node-publish", "node")])
def test_a_release_can_be_tagged_again_and_publishes_the_same_version(job, prefix):
    """A tag never moves, so a publish that failed before its registry took the version needs a second name for it."""
    text = _publish_job(job)
    rule = re.search(r"CI_COMMIT_TAG =~ /(.+)/$", text, re.M).group(1)
    strip = "\n".join(re.findall(r"^\s+(TAG_VERSION=.+)$", text, re.M))
    for tag, version in ((f"{prefix}-v0.2.0", "0.2.0"), (f"{prefix}-v0.2.0-r2", "0.2.0"), (f"{prefix}-v1.10.3-r12", "1.10.3")):
        assert re.search(rule, tag), tag
        said = subprocess.run(["sh", "-c", f'{strip}\nprintf %s "$TAG_VERSION"'], env={"CI_COMMIT_TAG": tag},
                              capture_output=True, text=True, timeout=30, check=True)
        assert said.stdout == version
    for tag in (f"{prefix}-v0.2", f"{prefix}-v0.2.0-beta", f"{prefix}-v0.2.0-r"):
        assert not re.search(rule, tag), tag


def test_the_node_release_asks_npm_for_no_attestation_our_runners_cannot_give():
    """24 Dec 2026: npm answered 422 to node-v0.2.0, "Unsupported GitLab CI runner environment: self-hosted"."""
    text = _publish_job("sdk-node-publish")
    assert "tags: [deploy]" in text
    assert 'NPM_CONFIG_PROVENANCE: "false"' in text
    assert "SIGSTORE_ID_TOKEN" not in text


def test_the_node_release_tries_again_with_a_new_token():
    """24 Dec 2026: the job waited 8 minutes for room, npm no longer took its token, and the next try published."""
    assert re.search(r"^  retry:\n    max: 2\n    when: script_failure$", _publish_job("sdk-node-publish"), re.M)


def _pkg(name):
    return next(p for p in check_released.PACKAGES if p.name == name)


def test_a_version_pypi_does_not_hold_fails_and_names_its_tag():
    code, words = check_released.verdict(_pkg("sentisift"), "9.9.9", frozenset(), None)
    assert code == 1
    assert "py-v9.9.9" in words


def test_requirements_changed_under_a_released_version_fail():
    wanted = check_released.runtime_requirements(["httpx>=0.25,<1", "pydantic>=2.0,<3"])
    record = {"info": {"requires_dist": ["httpx>=0.25", "pydantic>=2.0"]}}
    code, words = check_released.verdict(_pkg("sentisift"), "0.1.3", wanted, record)
    assert code == 1
    assert "Bump the version" in words


def test_the_same_requirements_in_pypi_s_spelling_pass():
    wanted = check_released.runtime_requirements(["httpx>=0.25,<1", "pydantic>=2.0,<3"])
    record = {"info": {"requires_dist": ["httpx<1,>=0.25", "pydantic<3,>=2.0", 'pytest>=7.0; extra == "dev"']}}
    assert check_released.verdict(_pkg("sentisift"), "0.1.4", wanted, record)[0] == 0


def test_an_npm_version_with_other_dependencies_fails_and_the_same_passes():
    package = _pkg("@sentisift/client")
    wanted = check_released.npm_requirements({"dependencies": {"undici": "^6.0.0"}})
    assert check_released.verdict(package, "0.1.5", wanted, {"dependencies": {"undici": ">=6"}})[0] == 1
    assert check_released.verdict(package, "0.1.5", wanted, {"dependencies": {"undici": "^6.0.0"}})[0] == 0
    code, words = check_released.verdict(package, "0.1.5", wanted, None)
    assert code == 1 and "node-v0.1.5" in words


def test_the_npm_address_keeps_the_scope():
    assert check_released._url(_pkg("@sentisift/client"), "0.1.4") == (
        "https://registry.npmjs.org/@sentisift%2Fclient/0.1.4")


def test_a_registry_that_cannot_be_asked_is_said_and_passes_nothing(monkeypatch, capsys):
    def refused(package, version, fetch=None):
        raise OSError("no route to the registry")
    monkeypatch.setattr(check_released, "published", refused)
    assert check_released.main() == 2
    assert "nothing was checked" in capsys.readouterr().err


@pytest.mark.parametrize("text, key", [
    ("httpx>=0.25,<1", ("httpx", ("<1", ">=0.25"))),
    ("Pydantic (>=2.0, <3)", ("pydantic", ("<3", ">=2.0"))),
    ('respx>=0.20; extra == "dev"', None),
])
def test_a_requirement_reads_the_same_in_either_spelling(text, key):
    assert check_released.requirement_key(text) == key
