"""Check the closed message subset used by the M3 contract on actual wire responses."""

from datetime import datetime
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[4]
LANE = ROOT / "test/rp_analyzer_quality/m30"
SAMPLE = ROOT / "examples/m30"
REFERENCE = json.loads((LANE / "contract.json").read_text())
MESSAGES = json.loads((SAMPLE / "messages.json").read_text())


def require(value, condition: str) -> None:
    if not value:
        raise AssertionError(condition)


def matches(value, field: dict, schemas: dict) -> bool:
    """Only the keywords used by this service. Check HTTP shape separately from truth."""
    if "$ref" in field:
        return matches(value, schemas[field["$ref"].split("/")[-1]], schemas)
    if "const" in field and (type(value) is not type(field["const"]) or value != field["const"]):
        return False
    if "enum" in field and value not in field["enum"]:
        return False
    for joint in ("allOf", "anyOf", "oneOf"):
        if joint in field:
            n = sum(matches(value, child, schemas) for child in field[joint])
            if not {"oneOf": n == 1, "allOf": n == len(field[joint]), "anyOf": n > 0}[joint]:
                return False
    kind = field.get("type")
    if kind and type(value) is not {
        "string": str, "boolean": bool, "integer": int, "array": list, "object": dict, "null": type(None)
    }[kind]:
        return False
    if isinstance(value, dict):
        props = field.get("properties", {})
        if (set(field.get("required", [])) - value.keys()
                or (field.get("additionalProperties") is False and value.keys() - props.keys())):
            return False
        return all(matches(value[k], props[k], schemas) for k in value.keys() & props.keys())
    if isinstance(value, list):
        return (field.get("minItems", 0) <= len(value) <= field.get("maxItems", len(value))
                and (not field.get("uniqueItems") or len(set(value)) == len(value))
                and all(matches(element, field.get("items", {}), schemas) for element in value))
    if isinstance(value, str):
        if field.get("format") == "date-time" and datetime.fromisoformat(value).tzinfo is None:
            return False
        return (field.get("minLength", 0) <= len(value) <= field.get("maxLength", len(value))
                and bool(re.fullmatch(field.get("pattern", r"(?s).*"), value)))
    return type(value) is not int or field.get("minimum", value) <= value <= field.get("maximum", value)


def check_schema(actual: dict) -> None:
    """Compare routes, caller protection and status codes, ignoring component class names."""
    require(actual == json.loads((ROOT / "docs/phases/m30-openapi.json").read_text()), "served vs saved schema")
    require(REFERENCE["paths"].keys() == actual["paths"].keys(), "operation paths")
    for path, methods in REFERENCE["paths"].items():
        require(methods.keys() == actual["paths"][path].keys(), path)
        for verb, ref in methods.items():
            op = actual["paths"][path][verb]
            security = op.get("security", actual.get("security", []))
            require(bool(security) == (not path.startswith("/health/")), "caller required")
            for entry in security:
                require(len(entry) == 1, "one service identity")
                scheme = actual["components"]["securitySchemes"][next(iter(entry))]
                require((scheme["type"], scheme["scheme"]) == ("http", "bearer"), "service auth")
            require(op["operationId"] == ref["operationId"], "operation name")
            require(op["responses"].keys() == ref["responses"].keys(), "response codes for " + path)

            def parameters(operation):
                return {(p["name"].lower(), p["in"], p.get("required", False))
                        for p in operation.get("parameters", [])}

            require(parameters(op) == parameters(ref), "parameter set for " + path)
            require(op.get("requestBody", {}).get("required") == ref.get("requestBody", {}).get("required"),
                    "required body")
            for status, response in ref["responses"].items():
                schema = response["content"]["application/json"]["schema"]
                reference = schema.get("allOf", [schema])[0]["$ref"].split("/")[-1]
                validate_response(actual, path, verb, int(status), MESSAGES[reference])
            if verb == "post":
                message = MESSAGES[ref["operationId"].title()]
                body = op["requestBody"]["content"]["application/json"]["schema"]
                require(matches(message, body, actual["components"]["schemas"]), "body example")
    require(MESSAGES.keys() == REFERENCE["components"]["schemas"].keys(), "sample set")
    for name, sample in MESSAGES.items():
        shapes = REFERENCE["components"]["schemas"]
        require(matches(sample, shapes[name], shapes), "example " + name)


def validate_response(api: dict, path: str, verb: str, code: int, value: dict) -> None:
    for schema in (REFERENCE, api):
        response = schema["paths"][path][verb]["responses"][str(code)]
        shape = response["content"]["application/json"]["schema"]
        require(matches(value, shape, schema["components"]["schemas"]), f"wire {verb} {path} {code}")
