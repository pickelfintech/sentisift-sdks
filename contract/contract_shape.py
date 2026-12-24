"""The API's contract as a program reads it: is this body what openapi.json names, what can it look like, has it moved.

`problems(body, schema, spec)` names every way a body leaves its schema, a key the schema does not name included.
`samples(schema, spec)` writes the smallest and the fullest body a schema allows. `stamp(spec)` is one short code
of the shapes POST /api/v1/analyze and GET /api/v1/results take and answer, their prose left out, so a reworded
description moves nothing and a new or renamed field does. openapi.json carries it in info["x-answer-shape"].

Standard library alone. Three places run the same file: this repository's tests (api_service/test_answer_contract.py),
the hourly probe of the published packages on the server (infra/server/ops/package_probe.py), and the public client
packages' own tests, which hold a byte copy (sentisift-sdks, contract/contract_shape.py).

A keyword of JSON Schema this file does not know raises, so no rule of the contract is ever skipped unseen.

    python contract_shape.py stamp openapi.json     print the stamp
    python contract_shape.py samples openapi.json   print the answers' smallest and fullest samples, as JSON
"""

import datetime
import hashlib
import json
import re
import sys
import urllib.parse
import zlib

#: The words of a schema that say nothing about a body's shape.
PROSE = ("description", "example", "examples", "title", "default", "deprecated")
#: Every keyword this file reads. Another one raises.
KNOWN = frozenset(PROSE) | {"$ref", "type", "required", "properties", "additionalProperties", "items", "minItems",
                            "maxItems", "enum", "minimum", "maximum", "oneOf", "format", "nullable"}
TYPES = {"object": dict, "array": list, "string": str, "integer": int, "number": (int, float), "boolean": bool,
         "null": type(None)}
#: The operations the stamp covers: what a client package sends and reads.
STAMPED = (("/api/v1/analyze", "post"), ("/api/v1/results", "get"))
ANSWER = "AnalyzeResponse"
STAMP_KEY = "x-answer-shape"


class UnknownRule(Exception):
    """The contract uses a word this file cannot judge a body by."""


def resolve(node, spec):
    """The schema or response a $ref points at, followed to its end. A rule beside a $ref still holds."""
    beside = {}
    while "$ref" in node:
        beside = {**{key: value for key, value in node.items() if key != "$ref"}, **beside}
        target = spec
        for step in node["$ref"].lstrip("#/").split("/"):
            target = target[step.replace("~1", "/").replace("~0", "~")]
        node = target
    return {**node, **beside} if beside else node


def _schema(node, spec):
    node = resolve(node, spec)
    unknown = sorted(set(node) - KNOWN)
    if unknown:
        raise UnknownRule(f"the contract uses {', '.join(unknown)}, which api_service/contract_shape.py cannot judge: "
                          "teach it the rule before a body is held to this contract")
    return node


def _is(value, named):
    if named not in TYPES:
        raise UnknownRule(f"the contract names the type {named!r}, which api_service/contract_shape.py cannot judge")
    if isinstance(value, bool):
        return named == "boolean"
    return isinstance(value, TYPES[named])


def _bad_format(value, named):
    """Why a string is no `named`, or "". A format this file does not know raises."""
    if named == "uri":
        parts = urllib.parse.urlsplit(value)
        return "" if parts.scheme and parts.netloc else "is no full address"
    if named == "date-time":
        try:
            moment = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return "is no ISO time"
        return "" if moment.tzinfo else "names no time zone"
    if named == "email":
        return "" if re.fullmatch(r"[^@\s]+@[^@\s]+", value) else "is no mail address"
    raise UnknownRule(f"the contract names the format {named!r}, which api_service/contract_shape.py cannot judge")


def problems(body, schema, spec, at="body"):
    """Every way `body` leaves `schema`, each as one line naming the place. An empty list is a body that holds."""
    schema = _schema(schema, spec)
    if "oneOf" in schema:
        readings = [problems(body, option, spec, at) for option in schema["oneOf"]]
        fitting = sum(1 for reading in readings if not reading)
        if fitting == 1:
            return []
        return [f"{at} fits {fitting} of the {len(readings)} shapes it may take"] + min(readings, key=len)
    if body is None and schema.get("nullable"):
        return []
    if "type" in schema:
        named = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(_is(body, one) for one in named):
            return [f"{at} is {type(body).__name__}, and the contract says {' or '.join(named)}"]
    found = []
    if "enum" in schema and body not in schema["enum"]:
        found.append(f"{at} is {body!r}, which is none of {schema['enum']}")
    if isinstance(body, str) and "format" in schema:
        wrong = _bad_format(body, schema["format"])
        if wrong:
            found.append(f"{at} {wrong}: {body[:80]!r}")
    if isinstance(body, (int, float)) and not isinstance(body, bool):
        if "minimum" in schema and body < schema["minimum"]:
            found.append(f"{at} is {body}, under {schema['minimum']}")
        if "maximum" in schema and body > schema["maximum"]:
            found.append(f"{at} is {body}, over {schema['maximum']}")
    if isinstance(body, list):
        if len(body) < schema.get("minItems", 0):
            found.append(f"{at} holds {len(body)}, under {schema['minItems']}")
        if "maxItems" in schema and len(body) > schema["maxItems"]:
            found.append(f"{at} holds {len(body)}, over {schema['maxItems']}")
        for index, item in enumerate(body):
            found += problems(item, schema.get("items", {}), spec, f"{at}[{index}]")
    if isinstance(body, dict):
        named = schema.get("properties", {})
        found += [f"{at} lacks {name}" for name in schema.get("required", []) if name not in body]
        more = schema.get("additionalProperties")
        for name, value in body.items():
            if name in named:
                found += problems(value, named[name], spec, f"{at}.{name}")
            elif isinstance(more, dict):
                found += problems(value, more, spec, f"{at}.{name}")
            elif more is not True and named:
                # A closed reading: the server says nothing its contract does not name.
                found.append(f"{at}.{name} is in no contract")
    return found


def answer_schema(spec, path, method, code):
    """The schema openapi.json names for one answer, or None where it lists no such code or names no JSON body."""
    answers = spec["paths"][path][method]["responses"]
    if str(code) not in answers:
        return None
    return resolve(answers[str(code)], spec).get("content", {}).get("application/json", {}).get("schema")


def _sample(schema, spec, full, name=""):
    schema = _schema(schema, spec)
    if "oneOf" in schema:
        empty = next((one for one in schema["oneOf"] if _schema(one, spec).get("type") == "null"), None)
        filled = next(one for one in schema["oneOf"] if one is not empty)
        return _sample(filled if full or empty is None else empty, spec, full, name)
    if "enum" in schema:
        return schema["enum"][-1 if full else 0]
    named = schema.get("type", "object")
    if isinstance(named, list):
        named = next((one for one in named if one != "null"), "null") if full else named[0]
    if named == "object":
        fields = schema.get("properties", {})
        kept = [one for one in fields if full or one in schema.get("required", [])]
        body = {one: _sample(fields[one], spec, full, one) for one in kept}
        more = schema.get("additionalProperties")
        if full and more:
            body["another"] = _sample(more, spec, full, "another") if isinstance(more, dict) else "kept"
        return body
    if named == "array":
        return [_sample(schema.get("items", {}), spec, full, name)] * (max(1, schema.get("minItems", 0)) if full
                                                                      else schema.get("minItems", 0))
    if named == "string":
        written = {"uri": "https://example.com/article-123", "date-time": "2026-12-22T18:00:00+00:00",
                   "email": "reader@example.com"}.get(schema.get("format"))
        return written or (f"{name} שלום" if full else "")
    if named in ("integer", "number"):
        low, high = schema.get("minimum", 0), schema.get("maximum")
        if not full:
            return low
        # A figure of its own for each field, so a client that reads one field into another is caught.
        mark = zlib.crc32(name.encode("utf-8")) % 900
        if named == "integer":
            return low + 1 + mark if high is None else min(high, low + 1 + mark)
        return low + 1 + mark + 0.5 if high is None else round(low + (high - low) * (0.5 + mark / 2000), 4)
    if named == "boolean":
        return bool(full)
    return None


def samples(schema, spec):
    """{"smallest": ..., "fullest": ...}: the least and the most a body of `schema` carries. Both hold to it."""
    return {"smallest": _sample(schema, spec, False), "fullest": _sample(schema, spec, True)}


def answers(spec):
    """The two samples of a 200 answer, with SentiSift's own comments told from a reader's as the server does."""
    found = samples({"$ref": f"#/components/schemas/{ANSWER}"}, spec)
    comment = {"$ref": "#/components/schemas/ProcessedComment"}
    reader = {**_sample(comment, spec, True), "is_influence": False}
    for name in ("author_disclosure", "persona_display_name"):
        reader.pop(name, None)
    found["fullest"]["comments"] = [reader]
    found["fullest"]["influence_comments"] = [{**_sample(comment, spec, True), "is_influence": True}]
    return found


def _written(value):
    """One spelling of a value, to sort by: the order a contract lists its choices in says nothing."""
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


def _bare(node, spec, seen):
    """A schema with its prose out and its references written in, a schema inside itself by its name."""
    if "$ref" in node:
        if node["$ref"] in seen:
            return {"again": node["$ref"]}
        seen = seen | {node["$ref"]}
    node = _schema(node, spec)
    bare = {}
    for key, value in node.items():
        if key in PROSE:
            continue
        if key == "properties":
            value = {name: _bare(one, spec, seen) for name, one in value.items()}
        elif key == "oneOf":
            value = sorted((_bare(one, spec, seen) for one in value), key=_written)
        elif key == "enum":
            value = sorted(value, key=_written)
        elif key == "items" or (key == "additionalProperties" and isinstance(value, dict)):
            value = _bare(value, spec, seen)
        elif key in ("required", "type") and isinstance(value, list):
            value = sorted(value)
        bare[key] = value
    return bare


def stamp(spec):
    """Sixteen characters that move when a field, a type, a rule, an answered code or the key's header of the two
    operations moves, and stand still when words or the order of a list do."""
    shapes = {}
    for path, method in STAMPED:
        operation = spec["paths"][path][method]
        asked = [resolve(one, spec) for one in spec["paths"][path].get("parameters", []) + operation.get("parameters", [])]
        doors = operation.get("security", spec.get("security", []))
        sent = operation.get("requestBody", {}).get("content", {}).get("application/json", {}).get("schema")
        shapes[f"{method} {path}"] = {
            "sent": _bare(sent, spec, frozenset()) if sent else None,
            "asked": sorted(([one["name"], one.get("in"), bool(one.get("required")),
                              _bare(one.get("schema", {}), spec, frozenset())] for one in asked), key=_written),
            "signed": sorted(([{word: held for word, held in spec["components"]["securitySchemes"][name].items()
                                if word not in PROSE} for name in door] for door in doors), key=_written),
            "answered": {code: _bare(answer_schema(spec, path, method, code) or {}, spec, frozenset())
                         for code in operation["responses"]},
        }
    return hashlib.sha256(_written(shapes).encode("utf-8")).hexdigest()[:16]


def main(arguments):
    if len(arguments) != 2 or arguments[0] not in ("stamp", "samples"):
        print(__doc__.strip().splitlines()[-2].strip(), file=sys.stderr)
        return 2
    with open(arguments[1], encoding="utf-8") as handle:
        spec = json.load(handle)
    print(stamp(spec) if arguments[0] == "stamp" else json.dumps(answers(spec), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
