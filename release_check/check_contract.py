"""Is this repository's copy of the API's contract the one the API serves today? (sdk-contract)

From 25 May 2026 the published packages could not read the API's answers. The API had moved, its contract had not
been compared with anything here, and nothing said so. Every test in this repository reads ``contract/openapi.json``,
so the copy has to be the live file: this asks https://sentisift.com/openapi.json on every main pipeline and every
tag, and no package publishes past a red.

A difference means the API moved. Take the new copy, regenerate the samples, and let the tests name every model
that has to follow (RELEASE_RUNBOOK.md, "The contract").

Exit 0 when the bytes are the same, 1 when they differ, 2 when the live file could not be read (a check that could
not run is no pass).

Standard library only, so the slim CI image runs it as it is.
"""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

CONTRACT = Path(__file__).resolve().parent.parent / "contract"
LIVE = "https://sentisift.com/openapi.json"
TAKE = "curl -s https://sentisift.com/openapi.json -o contract/openapi.json"

sys.path.insert(0, str(CONTRACT))
import contract_shape  # noqa: E402


def fetch() -> bytes:
    request = urllib.request.Request(LIVE, headers={"User-Agent": "sentisift-sdks release check"})
    with urllib.request.urlopen(request, timeout=30) as answer:
        return answer.read()


def verdict(copy: bytes, live: bytes) -> tuple[int, str]:
    if copy == live:
        return 0, f"contract/openapi.json is the file {LIVE} serves."
    try:
        ours, theirs = (contract_shape.stamp(json.loads(one)) for one in (copy, live))
    except (ValueError, KeyError, contract_shape.UnknownRule) as unread:
        return 2, f"{LIVE} answered something this check cannot read ({type(unread).__name__}: {unread})."
    moved = (f"the shape of the answers moved ({ours} here, {theirs} live), so the models have to follow and a release is owed"
             if ours != theirs else "the shapes are the same, and only words or other routes moved")
    return 1, f"contract/openapi.json is not the file {LIVE} serves: {moved}. Take it: {TAKE}"


def main() -> int:
    try:
        live = fetch()
    except OSError as err:
        print(f"check_contract: {LIVE} could not be asked ({type(err).__name__}: {err}), so nothing was compared.",
              file=sys.stderr)
        return 2
    code, words = verdict((CONTRACT / "openapi.json").read_bytes(), live)
    print(words, file=sys.stderr if code else sys.stdout)
    return code


if __name__ == "__main__":
    sys.exit(main())
