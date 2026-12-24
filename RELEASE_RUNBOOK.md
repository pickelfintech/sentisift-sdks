# Release runbook

How a change to the three packages reaches the people who install them: `sentisift` and `sentisift-mcp` on PyPI, `@sentisift/client` on npm. `RELEASE_CHECKLIST.md` lists the files each change touches.

## The contract

The API's contract is one file, https://sentisift.com/openapi.json, and `contract/openapi.json` is a byte copy of it. Every model, type and test here reads the copy.

From 25 May to December 2026 the published packages could not read the API's answers. The API had moved, and nothing compared the two. Three checks hold them together now:

| The condition | The check | When it runs |
|---|---|---|
| Every model and type is the copy, field for field | `python/tests/test_contract.py`, `mcp/tests/test_contract.py`, `node/tests/contract.test.ts` | every change, before it reaches main |
| The copy is the file the API serves | `release_check/check_contract.py`, job `sdk-contract` | every main pipeline and every tag. No tag publishes past a red |
| The registries serve what the source names | `release_check/check_released.py`, job `sdk-released` | every main pipeline |

**When the API's contract moves:**

1. Take the new copy, and `contract/contract_shape.py` with it where the API's repository changed that file:
   ```bash
   curl -s https://sentisift.com/openapi.json -o contract/openapi.json
   python contract/contract_shape.py samples contract/openapi.json > contract/samples.json
   ```
2. Run the tests. They name every model, type and stamp that has to follow. `CONTRACT_SHAPE` (in `python/src/sentisift/_models.py` and `node/src/version.ts`) takes what `python contract/contract_shape.py stamp contract/openapi.json` prints.
3. Release. Since 0.2.0 the contract only grows: a field may be added, and one that leaves or changes its name needs a release that reads both first.

## Which packages release

| What changed | Release |
|---|---|
| `python/src` | `sentisift`, and `sentisift-mcp` when its tools or its pin follow |
| `mcp/src` | `sentisift-mcp` |
| `node/src` | `@sentisift/client` |
| Documents, tests or CI alone | none |

Before 1.0.0 a patch never breaks code, and a minor may. A minor says how in its changelog and in the README's "Upgrading" section, and code written for the version before keeps running wherever a deprecated name can carry it.

## The steps

1. **Versions.** Python: `python/pyproject.toml` and `_version.py`. MCP: `mcp/pyproject.toml`, `_version.py`, and the pin `sentisift>=0.N.0,<0.N+1`. Node: `package.json`, `src/version.ts` and both version lines of `package-lock.json`. `release_check` fails while any two of them differ.
2. **Changelogs.** An entry `## [version] - YYYY-MM-DD` at the top of each package's `CHANGELOG.md`, what broke first.
3. **Tests.** The script lines of the four test jobs in `.gitlab-ci.yml`, run from the repository root.
4. **Main.** A change reaches main only after the four test jobs pass on its own branch, `pf-gate/<sha>`. Main's `sdk-released` is then red by design until the tags are out, and it names each tag to push.
5. **Tags, in this order.** `sentisift-mcp` installs `sentisift` from PyPI, so its tag waits until PyPI serves the version its pin asks for.
   ```bash
   git tag -a py-v0.N.P -m "sentisift 0.N.P" && git push origin py-v0.N.P
   curl -s https://pypi.org/pypi/sentisift/json | python3 -c "import json,sys; print(json.load(sys.stdin)['info']['version'])"
   git tag -a mcp-v0.N.P -m "sentisift-mcp 0.N.P" && git push origin mcp-v0.N.P
   git tag -a node-v0.N.P -m "@sentisift/client 0.N.P" && git push origin node-v0.N.P
   ```
   A tag publishes for everyone, and neither registry takes a version back. The owner says yes first. A tag never moves either: a release whose publish job failed before its registry took the version is tagged again as `node-v0.N.P-r2`, on the commit that mends it, and publishes the same version.
6. **Proof, with no key.** Run main's `sdk-released` again: it turns green when both registries serve the three versions with the requirements the source names. Then install each package fresh and read the contract through it. `SENTISIFT_BASE_URL` points a package at a server of your own that serves the two answers of `contract/samples.json`.

## Publishing rights

Every job publishes by OIDC, so no token stands anywhere.

- **PyPI** mints a short-lived token for a Trusted Publisher (pypi.org, each project's Publishing page). The two projects have an environment each, `publish-pypi` for `sentisift` and `publish-pypi-mcp` for `sentisift-mcp`. With one environment for both, PyPI mints a token for the wrong project and the upload answers 403.
- **npm** reads the job's `NPM_ID_TOKEN` itself (npm 11.5.1 or newer, so the job runs on `node:24`). The Trusted Publisher stands at npmjs.com, `@sentisift/client`, Settings: namespace `pickel-fintech`, project `sentisift-sdks`, CI file `.gitlab-ci.yml`, no environment. A published version shows `_npmUser.trustedPublisher.id: "gitlab"` at `https://registry.npmjs.org/@sentisift%2Fclient/<version>`.
- The three publish jobs run on the deploy lane alone (`tags: [deploy]`), on runners of our own. npm takes a build-provenance attestation only from GitLab's own runners, so `sdk-node-publish` asks for none (`NPM_CONFIG_PROVENANCE: "false"`).
- `py-v*`, `mcp-v*` and `node-v*` are protected tags in GitLab.

## When something fails

| Symptom | Cause | What to do |
|---|---|---|
| `sdk-contract` is red | The API's contract moved | "When the API's contract moves", above |
| `sdk-released` is red after a landing | The source names a version its registry does not hold | Push the tag it names |
| 403 from `upload.pypi.org` after a good mint | Two publishers match one claim | Each PyPI job keeps its own environment |
| 422 "Error verifying sigstore provenance bundle" from npm | The job asked for a provenance attestation on a runner of our own | Keep `NPM_CONFIG_PROVENANCE: "false"`, then tag the mended commit with `-r2` |
| `ENEEDAUTH` from npm | The job waited for room on a full runner past the few minutes npm takes its token | The job tries again by itself, twice. After that, press Retry when the runner has room |
| "Version mismatch" in a publish job | The tag and the manifest differ | Fix the version in a new commit, then tag that one |
| `pip` finds the version before | Its index cache | `pip install --no-cache-dir`, or read `https://pypi.org/pypi/<name>/json` |

## A broken version

Publish the fix as a new version first. Then the owner, signed in:

- **PyPI:** yank the broken version on its release page (`https://pypi.org/manage/project/<name>/release/<version>/`). An install that pins it exactly (`==`) still works and shows the reason you typed. Any other passes it by, so a range that allows yanked versions alone (`<0.2`) finds nothing and fails.
- **npm:** `npm login --auth-type=web`, then `npm deprecate "@sentisift/client@<range>" "<what is wrong and which version to use>"`, then `npm logout`. npm opens a page in the browser for the sign-in and a second one for the deprecation. The account confirms each with its security key, and a page lives five minutes. Past them npm asks for a username and a password, which that account cannot finish: press Control+C and start again. npm's site itself deprecates the whole package alone.
