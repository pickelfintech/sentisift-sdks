"""Does each registry serve the package this repo's source names? Run on every main pipeline (sdk-released).

sentisift 0.1.3 went to PyPI asking "httpx>=0.25" and "pydantic>=2.0" with no
upper bound, and sentisift-mcp pulls it, so a new httpx or pydantic major would
break every fresh `uvx sentisift-mcp`. The same fault killed The13F's the13f-mcp
for eleven weeks: mcp 2.0.0 broke it, the bound reached the source under the
same version, no tag followed, and PyPI kept serving the unbounded release. This
check fails a main pipeline while a package's source and its registry disagree:

  * the version the manifest names is not on the registry: push its tag;
  * it is there with other runtime dependencies: bump the version, then tag.

Exit 0 when every package agrees, 1 when one disagrees, 2 when a registry could
not be asked (said in words: a check that could not run is no pass).

Standard library only, so the slim CI image runs it as it is.
"""
from __future__ import annotations

import json
import re
import sys
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(.*)$")


@dataclass(frozen=True)
class Package:
    name: str
    registry: str  # "pypi" or "npm"
    manifest: str  # repo-relative
    tag: str  # the tag prefix that publishes it


PACKAGES = (
    Package("sentisift", "pypi", "python/pyproject.toml", "py-v"),
    Package("sentisift-mcp", "pypi", "mcp/pyproject.toml", "mcp-v"),
    Package("@sentisift/client", "npm", "node/package.json", "node-v"),
)


def requirement_key(text: str) -> tuple[str, tuple[str, ...]] | None:
    """``("httpx", ("<1", ">=0.25"))`` for ``"httpx>=0.25,<1"``, or None for an extra's requirement."""
    body, _, marker = text.partition(";")
    if "extra" in marker:
        return None
    found = _NAME.match(body)
    if not found:
        raise ValueError(f"a requirement this check cannot read: {text!r}")
    name = re.sub(r"[-_.]+", "-", found.group(1)).lower()
    rest = found.group(2).strip().strip("()")
    specs = tuple(sorted(s.replace(" ", "") for s in rest.split(",") if s.strip()))
    return name, specs


def runtime_requirements(requirements) -> frozenset:
    return frozenset(key for key in (requirement_key(r) for r in requirements or ()) if key is not None)


def npm_requirements(manifest: dict) -> frozenset:
    """Every dependency an install of the package pulls, as ``(field, name, range)``."""
    return frozenset(
        (field, name, str(spec).strip())
        for field in ("dependencies", "peerDependencies", "optionalDependencies")
        for name, spec in (manifest.get(field) or {}).items()
    )


def source(package: Package) -> tuple[str, frozenset]:
    text = (REPO / package.manifest).read_text(encoding="utf-8")
    if package.registry == "pypi":
        project = tomllib.loads(text)["project"]
        return project["version"], runtime_requirements(project["dependencies"])
    manifest = json.loads(text)
    return manifest["version"], npm_requirements(manifest)


def _url(package: Package, version: str) -> str:
    if package.registry == "pypi":
        return f"https://pypi.org/pypi/{package.name}/{version}/json"
    return f"https://registry.npmjs.org/{urllib.parse.quote(package.name, safe='@')}/{version}"


def published(package: Package, version: str, fetch=None) -> dict | None:
    """The registry's record of ``version``, or None when the registry holds no such version."""
    url = _url(package, version)
    if fetch is not None:
        return fetch(url)
    try:
        with urllib.request.urlopen(url, timeout=30) as answer:
            return json.load(answer)
    except urllib.error.HTTPError as err:
        if err.code == 404:
            return None
        raise


def served(package: Package, record: dict) -> frozenset:
    if package.registry == "pypi":
        return runtime_requirements(record.get("info", {}).get("requires_dist"))
    return npm_requirements(record)


def verdict(package: Package, version: str, wanted: frozenset, record: dict | None) -> tuple[int, str]:
    where = "PyPI" if package.registry == "pypi" else "npm"
    if record is None:
        return 1, (f"{package.manifest} names {package.name} {version}, which {where} does not hold. "
                   f"Push tag {package.tag}{version} to publish it (RELEASE_RUNBOOK.md).")
    have = served(package, record)
    if have != wanted:
        return 1, (f"{where} serves {package.name} {version} with {sorted(have)}, and {package.manifest} "
                   f"now asks {sorted(wanted)} under the same version. Bump the version, then push its "
                   f"{package.tag} tag, or every fresh install keeps the old requirements.")
    return 0, f"{where} serves {package.name} {version} with the requirements the source names."


def main() -> int:
    worst = 0
    for package in PACKAGES:
        version, wanted = source(package)
        try:
            record = published(package, version)
        except (OSError, ValueError) as err:
            print(f"check_released: the registry could not be asked about {package.name} {version} "
                  f"({type(err).__name__}: {err}), so nothing was checked for it.", file=sys.stderr)
            worst = max(worst, 2)
            continue
        code, words = verdict(package, version, wanted, record)
        print(words, file=sys.stderr if code else sys.stdout)
        if code and worst != 2:
            worst = code
    return worst


if __name__ == "__main__":
    sys.exit(main())
