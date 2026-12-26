"""Language-neutral evaluator result contract and SARIF 2.1.0 export adapter.

Internal contract (JSON):
  {
    "contract": "software-fitness-evaluator-result/1.0",
    "subject": {"target", "revision", "revision_type", "dirty"},
    "criterion": {"ref", "version", "content_hash"},
    "evaluator": {"ref", "version", "content_hash"},
    "outcome": "passed" | "failed" | "not-applicable" | "not-evaluated" | "unavailable",
    "handling": {
      "criterion_definition": "compliance" | "violation" | "insufficient_evidence"
                               | "non_applicability" | "unsupported" | "unavailable",
      "unsupported": bool,
      "ambiguous": bool,
      "notes": [str, ...]
    },
    "scope": {"description", "paths", "excluded"},
    "evidence": [{"kind", "location", "observed", "reproduce"}, ...],
    "limitations": [str, ...]
  }

Criterion definitions map to the five-value outcome enum as:
  compliance            -> passed
  violation             -> failed
  non_applicability     -> not-applicable
  insufficient_evidence -> not-evaluated
  unsupported           -> not-evaluated (with handling.unsupported = true)
  source unavailable    -> unavailable
"""

import hashlib
import json

CONTRACT = "software-fitness-evaluator-result/1.0"
OUTCOMES = [
    "passed",
    "failed",
    "not-applicable",
    "not-evaluated",
    "unavailable",
]

DEFINITION_TO_OUTCOME = {
    "compliance": "passed",
    "violation": "failed",
    "non_applicability": "not-applicable",
    "insufficient_evidence": "not-evaluated",
    "unsupported": "not-evaluated",
    "unavailable": "unavailable",
}


def canonical_json(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_text(text):
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def artifact_ref(doc):
    return {
        "ref": doc["id"],
        "version": doc["version"],
        "content_hash": doc["content_hash"],
    }


def make_result(
    *,
    subject,
    criterion,
    manifest,
    definition,
    evidence,
    limitations,
    scope,
    notes=None,
    unsupported=False,
    ambiguous=False,
):
    """Build a result dict from a criterion definition outcome."""
    outcome = DEFINITION_TO_OUTCOME[definition]
    return {
        "contract": CONTRACT,
        "subject": subject,
        "criterion": artifact_ref(criterion),
        "evaluator": artifact_ref(manifest),
        "outcome": outcome,
        "handling": {
            "criterion_definition": definition,
            "unsupported": bool(unsupported),
            "ambiguous": bool(ambiguous),
            "notes": list(notes or []),
        },
        "scope": scope,
        "evidence": list(evidence),
        "limitations": list(limitations),
    }


def evidence_item(kind, location, observed, reproduce=""):
    return {
        "kind": kind,
        "location": location,
        "observed": observed,
        "reproduce": reproduce,
    }


def _sarif_result(result):
    outcome = result["outcome"]
    kind = {
        "passed": "pass",
        "failed": "fail",
        "not-applicable": "notApplicable",
        "not-evaluated": "review",
        "unavailable": "open",
    }[outcome]
    level = {
        "passed": "none",
        "failed": "error",
        "not-applicable": "none",
        "not-evaluated": "warning",
        "unavailable": "warning",
    }[outcome]

    locations = []
    related = []
    for item in result["evidence"]:
        loc = item.get("location", "")
        path, _, line_part = loc.partition(":")
        if not path:
            continue
        start = None
        if line_part:
            digits = ""
            for ch in line_part:
                if ch.isdigit():
                    digits += ch
                else:
                    break
            if digits:
                start = int(digits)
        location = {
            "physicalLocation": {
                "artifactLocation": {"uri": path},
            },
            "message": {"text": item.get("observed", "")},
        }
        if start is not None:
            location["physicalLocation"]["region"] = {"startLine": start}
        if not locations:
            locations.append(location)
        else:
            related.append(location)

    message = (
        f"{result['criterion']['ref']} outcome={outcome} "
        f"(evaluator {result['evaluator']['ref']}@{result['evaluator']['version']})"
    )
    fingerprint_basis = "|".join(
        [
            result["criterion"]["ref"],
            result["criterion"]["version"],
            result["evaluator"]["ref"],
            result["evaluator"]["version"],
            outcome,
            ";".join(item.get("location", "") for item in result["evidence"]),
        ]
    )
    sarif_result = {
        "ruleId": result["criterion"]["ref"],
        "kind": kind,
        "level": level,
        "message": {"text": message},
        "partialFingerprints": {
            "softwareFitness/v1": hashlib.sha256(
                fingerprint_basis.encode("utf-8")
            ).hexdigest()
        },
        "properties": {
            "outcome": outcome,
            "criterion": result["criterion"],
            "evaluator": result["evaluator"],
            "handling": result["handling"],
            "limitations": result["limitations"],
            "evidence": result["evidence"],
            "scope": result["scope"],
            "subject": result["subject"],
        },
    }
    if locations:
        sarif_result["locations"] = locations[:1]
    if related:
        sarif_result["relatedLocations"] = [
            dict(loc, id=index + 1) for index, loc in enumerate(related)
        ]
    return sarif_result


def to_sarif(result):
    """Export one result as a minimal SARIF 2.1.0 log (envelope adapter)."""
    return to_sarif_many([result])


def to_sarif_many(results):
    """Export one or more results as a single minimal SARIF 2.1.0 log."""
    runs = []
    for result in results:
        criterion = result["criterion"]
        evaluator = result["evaluator"]
        rule = {
            "id": criterion["ref"],
            "name": criterion["ref"],
            "shortDescription": {
                "text": f"Software fitness criterion {criterion['ref']}@{criterion['version']}"
            },
            "properties": {
                "criterion": criterion,
                "evaluator": evaluator,
            },
        }
        run = {
            "tool": {
                "driver": {
                    "name": "software-fitness-reference-evaluator",
                    "version": evaluator["version"],
                    "informationUri": "https://github.com/pkking/software-fitness",
                    "rules": [rule],
                }
            },
            "taxonomies": [
                {
                    "name": "software-fitness-criteria",
                    "version": "1.0",
                    "taxa": [{"id": criterion["ref"], "name": criterion["ref"]}],
                }
            ],
            "results": [_sarif_result(result)],
            "properties": {
                "criterionRef": criterion["ref"],
                "criterionVersion": criterion["version"],
                "criterionContentHash": criterion["content_hash"],
                "evaluatorRef": evaluator["ref"],
                "evaluatorVersion": evaluator["version"],
                "evaluatorContentHash": evaluator["content_hash"],
                "subject": result["subject"],
            },
        }
        runs.append(run)
    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": runs,
    }
