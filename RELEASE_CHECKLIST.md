# Release checklist

The files each change touches. `RELEASE_RUNBOOK.md` holds the order, the tags and the proof.

**The rule:** the API's contract, https://sentisift.com/openapi.json, says what an answer is. The three packages follow it, and the tests here read a copy of it.

## A field, a type or an endpoint moved in the API

- [ ] `contract/openapi.json`: the live file, byte for byte
- [ ] `contract/samples.json`: written by `contract/contract_shape.py`
- [ ] `python/src/sentisift/_models.py`: the model, and `CONTRACT_SHAPE`
- [ ] `node/src/types.ts`: the interface. `node/src/version.ts`: `CONTRACT_SHAPE`
- [ ] A new endpoint: `_client.py` and `client.ts` each gain a method, `mcp/src/sentisift_mcp/server.py` a tool, and `OVERVIEW.md` a row
- [ ] The tool texts of `mcp/src/sentisift_mcp/server.py`: they are all an assistant knows of the answer

## Every release

- [ ] The version in every file `release_check` reads (runbook, step 1)
- [ ] A changelog entry a package
- [ ] The READMEs and the examples, where what a person writes changed. `release_check` fails one that teaches an answer the API ended
- [ ] A minor before 1.0.0: "Upgrading from" in the Python and Node READMEs, the old name beside the new
- [ ] `OVERVIEW.md`: the versions table and the release history
- [ ] The tests of the runbook's step 3 pass
- [ ] After the tags: `sdk-released` is green
