#!/usr/bin/env python3
"""Stdlib structural validator for framework schemas and artifacts.

Checks:
  - every JSON file under framework/ parses;
  - every artifact validates against its schema using a small JSON Schema
    draft 2020-12 subset validator (type, required, properties,
    additionalProperties, enum, const, pattern, items, minItems/maxItems,
    minimum/maximum, local $ref);
  - criterion-specific rules (citation shape, context-required consistency,
    no quote field anywhere);
  - evaluator-manifest rules (path/id/version shape, criterion existence and
    approved status, criterion content hash match, five unique outcomes,
    mandatory limitations, context-required cannot_evaluate_when);
  - the canonical content-hash chain via content_hash.check().

No third-party dependencies. Exit 0 on success, 1 on any error.
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SCHEMAS = ROOT / "schemas"

sys.path.insert(0, str(HERE))
import content_hash  # noqa: E402

KIND_TO_SCHEMA = {
    "criterion": "criterion.schema.json",
    "evaluator-manifest": "evaluator-manifest.schema.json",
    "evaluation-run": "evaluation-run.schema.json",
    "baseline-manifest": "baseline-manifest.schema.json",
    "approval-record": "approval-record.schema.json",
    "protection-policy": "protection-policy.schema.json",
    "validation-case-set": "validation-case-set.schema.json",
    "validation-config": "validation-config.schema.json",
    "validation-report": "validation-report.schema.json",
    "verification-report": "verification-report.schema.json",
    "heldout-manifest": "heldout-manifest.schema.json",
}


def resolve_ref(root_schema, ref):
    if not ref.startswith("#/"):
        raise ValueError(f"unsupported $ref: {ref}")
    node = root_schema
    for part in ref[2:].split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        node = node[part]
    return node


def type_ok(value, expected):
    if isinstance(expected, list):
        return any(type_ok(value, t) for t in expected)
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "null":
        return value is None
    raise ValueError(f"unknown schema type: {expected}")


def validate_node(value, schema, root_schema, path, errors):
    if "$ref" in schema:
        return validate_node(
            value, resolve_ref(root_schema, schema["$ref"]), root_schema, path, errors
        )
    if "const" in schema and value != schema["const"]:
        errors.append(f"{path}: expected const {schema['const']!r}, got {value!r}")
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: {value!r} not in enum {schema['enum']}")
    if "type" in schema and not type_ok(value, schema["type"]):
        errors.append(f"{path}: expected type {schema['type']}, got {type(value).__name__}")
        return
    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            errors.append(f"{path}: shorter than minLength {schema['minLength']}")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errors.append(f"{path}: does not match pattern {schema['pattern']}")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path}: below minimum {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path}: above maximum {schema['maximum']}")
    if isinstance(value, dict):
        for req in schema.get("required", []):
            if req not in value:
                errors.append(f"{path}: missing required property {req!r}")
        props = schema.get("properties", {})
        for key, sub in value.items():
            if key in props:
                validate_node(sub, props[key], root_schema, f"{path}.{key}", errors)
            elif schema.get("additionalProperties") is False:
                errors.append(f"{path}: unexpected property {key!r}")
    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            errors.append(f"{path}: fewer than minItems {schema['minItems']}")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errors.append(f"{path}: more than maxItems {schema['maxItems']}")
        if "items" in schema:
            for i, item in enumerate(value):
                validate_node(item, schema["items"], root_schema, f"{path}[{i}]", errors)


def find_key(node, key, path=""):
    hits = []
    if isinstance(node, dict):
        for k, v in node.items():
            if k == key:
                hits.append(f"{path}.{k}" if path else k)
            hits.extend(find_key(v, key, f"{path}.{k}" if path else k))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            hits.extend(find_key(v, key, f"{path}[{i}]"))
    return hits


def main():
    errors = []
    parsed = {}
    for path in sorted(ROOT.rglob("*.json")):
        try:
            parsed[path] = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"{path.relative_to(ROOT)}: JSON parse error: {exc}")
    print(f"parsed {len(parsed)} JSON files under framework/")

    schemas = {}
    for path in sorted(SCHEMAS.glob("*.schema.json")):
        schemas[path.name] = json.loads(path.read_text(encoding="utf-8"))
    print(f"loaded {len(schemas)} schemas")

    for path, doc in parsed.items():
        if path.parent == SCHEMAS:
            continue
        kind = doc.get("kind") if isinstance(doc, dict) else None
        schema_name = KIND_TO_SCHEMA.get(kind)
        rel = path.relative_to(ROOT)
        if schema_name is None:
            errors.append(f"{rel}: unknown or missing kind {kind!r}")
            continue
        if schema_name not in schemas:
            errors.append(f"{rel}: missing schema {schema_name}")
            continue
        validate_node(doc, schemas[schema_name], schemas[schema_name], str(rel), errors)
        quote_hits = find_key(doc, "quote")
        if quote_hits:
            errors.append(f"{rel}: forbidden quote field at {quote_hits}")
        if kind == "criterion":
            if not re.match(
                r'^Clean Code \(1st ed\.\), Ch\. \d+ "[^"]+" / "[^"]+", p\. \d+$',
                doc.get("source_ref", ""),
            ):
                errors.append(f"{rel}: source_ref does not follow #17 citation convention")
            op = doc.get("operationalization", {})
            if op.get("hint") == "context-required":
                if op.get("reliably_operationalizable") is not False:
                    errors.append(f"{rel}: context-required criterion must set reliably_operationalizable=false")
                if not op.get("why_not_operationalizable"):
                    errors.append(f"{rel}: context-required criterion must explain why_not_operationalizable")
                if not op.get("required_context"):
                    errors.append(f"{rel}: context-required criterion must list required_context")
            for i, th in enumerate(doc.get("criterion", {}).get("heuristic", {}).get("thresholds", [])):
                if th.get("change_control") != "approval-required":
                    errors.append(f"{rel}: threshold[{i}] change_control must be approval-required")
        if kind == "evaluator-manifest":
            try:
                parts = path.relative_to(ROOT / "evaluators").parts
            except ValueError:
                parts = ()
            if (
                len(parts) != 2
                or parts[0] != doc.get("id")
                or parts[1] != f"{doc.get('version')}.json"
            ):
                errors.append(
                    f"{rel}: evaluator manifest path must be evaluators/<id>/<version>.json matching id/version"
                )
            crit_ref = doc.get("criterion", {})
            crit_path = (
                ROOT
                / "criteria"
                / str(crit_ref.get("ref"))
                / f"{crit_ref.get('version')}.json"
            )
            if not crit_path.is_file():
                errors.append(
                    f"{rel}: criterion artifact {crit_ref.get('ref')}@{crit_ref.get('version')} not found"
                )
            else:
                crit_doc = json.loads(crit_path.read_text(encoding="utf-8"))
                if (
                    crit_doc.get("id") != crit_ref.get("ref")
                    or crit_doc.get("version") != crit_ref.get("version")
                ):
                    errors.append(
                        f"{rel}: criterion ref/version mismatch with {crit_path.relative_to(ROOT)}"
                    )
                if crit_doc.get("status") != "approved":
                    errors.append(
                        f"{rel}: referenced criterion status is {crit_doc.get('status')!r}, expected approved"
                    )
                if crit_doc.get("content_hash") != crit_ref.get("content_hash"):
                    errors.append(
                        f"{rel}: criterion content_hash does not match referenced artifact"
                    )
                if crit_doc.get("operationalization", {}).get("reliably_operationalizable") is False:
                    lim = doc.get("outputs", {}).get("limitations", {})
                    if not lim.get("cannot_evaluate_when"):
                        errors.append(
                            f"{rel}: context-required criterion evaluator must list cannot_evaluate_when"
                        )
            outcomes = doc.get("outputs", {}).get("outcome_enum", [])
            expected_outcomes = [
                "passed",
                "failed",
                "not-applicable",
                "not-evaluated",
                "unavailable",
            ]
            if sorted(outcomes) != sorted(expected_outcomes) or len(set(outcomes)) != 5:
                errors.append(
                    f"{rel}: outputs.outcome_enum must be the five unique outcomes"
                )
            if doc.get("outputs", {}).get("limitations", {}).get("must_report") is not True:
                errors.append(f"{rel}: outputs.limitations.must_report must be true")
        if kind == "validation-case-set":
            crit_ref = doc.get("criterion", {})
            crit_path = (
                ROOT
                / "criteria"
                / str(crit_ref.get("ref"))
                / f"{crit_ref.get('version')}.json"
            )
            if not crit_path.is_file():
                errors.append(
                    f"{rel}: criterion artifact {crit_ref.get('ref')}@{crit_ref.get('version')} not found"
                )
            else:
                crit_doc = json.loads(crit_path.read_text(encoding="utf-8"))
                if crit_doc.get("status") != "approved":
                    errors.append(f"{rel}: referenced criterion must be approved")
                if crit_doc.get("content_hash") != crit_ref.get("content_hash"):
                    errors.append(f"{rel}: criterion content_hash does not match referenced artifact")
            cases = doc.get("cases", [])
            ids = [c.get("id") for c in cases]
            if len(ids) != len(set(ids)):
                errors.append(f"{rel}: duplicate case ids")
            categories = {c.get("category") for c in cases}
            missing = {"compliant", "violating", "ambiguous", "out-of-scope"} - categories
            if missing:
                errors.append(f"{rel}: missing required case categories {sorted(missing)}")
            definition_to_outcome = {
                "compliance": "passed",
                "violation": "failed",
                "non_applicability": "not-applicable",
                "insufficient_evidence": "not-evaluated",
                "unsupported": "not-evaluated",
                "unavailable": "unavailable",
            }
            for c in cases:
                expected_def = c.get("expected_definition")
                expected_out = c.get("expected_outcome")
                mapped = definition_to_outcome.get(expected_def)
                if mapped is not None and mapped != expected_out:
                    errors.append(
                        f"{rel}: case {c.get('id')} expected_outcome {expected_out!r} "
                        f"does not match expected_definition {expected_def!r}"
                    )
        if kind == "validation-config":
            thresholds = doc.get("thresholds", {})
            if thresholds.get("change_control") != "approval-required":
                errors.append(f"{rel}: thresholds.change_control must be approval-required")
            if doc.get("splits", {}).get("heldout", {}).get("on_hash_mismatch") != "unavailable":
                errors.append(f"{rel}: heldout on_hash_mismatch must be unavailable")
            if doc.get("protection", {}).get("on_missing_or_hash_mismatch") != "unavailable":
                errors.append(f"{rel}: protection on_missing_or_hash_mismatch must be unavailable")
            for split in ("public", "heldout", "overall"):
                for key in (
                    "min_agreement",
                    "max_false_negatives",
                    "max_false_positives",
                    "max_unexpected_unknown_outcomes",
                    "max_ambiguous_forced_verdicts",
                    "max_out_of_scope_forced_verdicts",
                    "min_repeatability",
                ):
                    if key not in thresholds.get(split, {}):
                        errors.append(f"{rel}: thresholds.{split} missing {key}")
        if kind == "validation-report":
            tr = doc.get("threshold_results", {})
            if tr.get("change_control") != "approval-required":
                errors.append(f"{rel}: threshold_results.change_control must be approval-required")
        print(f"[OK] schema {rel} ({kind})")

    print("\nHash chain check:")
    chain_rc = content_hash.check()
    if chain_rc != 0:
        errors.append("content hash chain broken")

    if errors:
        print("\nValidation errors:")
        for e in errors:
            print(f"  - {e}")
        print(f"\nFAILED with {len(errors)} error(s)")
        return 1
    print("\nAll framework JSON artifacts valid; hash chain consistent.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
