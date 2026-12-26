"""Evaluation runner: loads manifests, verifies criterion hashes, invokes evaluators."""

import json
from pathlib import Path

from .evaluators import all_evaluators, get_evaluator
from .manifests import (
    ManifestError,
    active_evaluator_manifests,
    list_evaluator_manifests,
    load_criterion,
    load_evaluator_manifest,
    verify_manifest,
)
from .target import TargetTree


def load_config(path):
    if not path:
        return None
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _run_manifest(manifest, target, revision=None, config=None):
    errors = verify_manifest(manifest)
    if errors:
        raise ManifestError("; ".join(errors))
    evaluator = get_evaluator(manifest["id"], manifest.get("version"))
    if evaluator is None:
        raise ManifestError(
            f"no runtime implementation registered for evaluator {manifest['id']}"
        )
    criterion = load_criterion(
        manifest["criterion"]["ref"], manifest["criterion"]["version"]
    )
    tree = TargetTree(target, revision=revision)
    result = evaluator.evaluate(criterion, manifest, tree, config)
    # Defensive identity checks: results always carry the pinned artifacts.
    if result["criterion"]["content_hash"] != criterion["content_hash"]:
        raise ManifestError("result criterion content_hash mismatch")
    if result["evaluator"]["content_hash"] != manifest["content_hash"]:
        raise ManifestError("result evaluator content_hash mismatch")
    return result


def run_evaluator(evaluator_id, target, version=None, revision=None, config=None):
    manifest = load_evaluator_manifest(evaluator_id, version)
    return _run_manifest(manifest, target, revision=revision, config=config)


def run_all(target, revision=None, config=None, manifests=None):
    selected = manifests if manifests is not None else active_evaluator_manifests()
    results = []
    for _path, manifest in selected:
        results.append(_run_manifest(manifest, target, revision=revision, config=config))
    return results


def fixture_expectation(evaluator_id, fixture_name):
    if "comments.context-sensitive" in evaluator_id:
        if fixture_name == "no-comments":
            return "not-applicable"
        return "not-evaluated"
    if "task-validation" in evaluator_id:
        if fixture_name in ("no-cli", "out-of-scope"):
            return "not-applicable"
        return "not-evaluated"
    return {
        "compliant": "passed",
        "violating": "failed",
        "ambiguous": "not-evaluated",
        "no-comments": "not-applicable",
    }.get(fixture_name, "unknown")


def run_demo(fixtures_dir, evaluator_filter=None, revision=None):
    fixtures_dir = Path(fixtures_dir)
    entries = []
    for path, manifest in active_evaluator_manifests():
        evaluator_id = manifest["id"]
        if evaluator_filter and evaluator_id != evaluator_filter:
            continue
        fixture_root = fixtures_dir / evaluator_id
        if not fixture_root.is_dir():
            continue
        for fixture_dir in sorted(p for p in fixture_root.iterdir() if p.is_dir()):
            if not any(fixture_dir.rglob("*.py")):
                continue
            config_path = fixture_dir / "fixture-config.cfg"
            fixture_config = (
                load_config(config_path) if config_path.is_file() else None
            )
            result = _run_manifest(
                manifest, fixture_dir, revision=revision, config=fixture_config
            )
            expected = fixture_expectation(evaluator_id, fixture_dir.name)
            entries.append(
                {
                    "evaluator": evaluator_id,
                    "criterion": manifest["criterion"]["ref"],
                    "fixture": fixture_dir.name,
                    "fixture_path": str(fixture_dir),
                    "expected_outcome": expected,
                    "outcome": result["outcome"],
                    "matched": result["outcome"] == expected,
                    "result": result,
                }
            )
    return entries
