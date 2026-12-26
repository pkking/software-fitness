"""Manifest and criterion loading, hash/version verification."""

import hashlib
import json
from pathlib import Path

FRAMEWORK_ROOT = Path(__file__).resolve().parent.parent
CRITERIA_DIR = FRAMEWORK_ROOT / "criteria"
EVALUATORS_DIR = FRAMEWORK_ROOT / "evaluators"

EXCLUDED_KEYS = {"content_hash", "signature", "approval"}


class ManifestError(Exception):
    pass


def canonical_bytes(doc):
    stripped = {k: v for k, v in doc.items() if k not in EXCLUDED_KEYS}
    return json.dumps(
        stripped, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def compute_content_hash(doc):
    return "sha256:" + hashlib.sha256(canonical_bytes(doc)).hexdigest()


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_criterion(ref, version):
    path = CRITERIA_DIR / ref / f"{version}.json"
    if not path.is_file():
        raise ManifestError(f"criterion artifact not found: {path}")
    return load_json(path)


def list_evaluator_manifests():
    manifests = []
    if not EVALUATORS_DIR.is_dir():
        return manifests
    for path in sorted(EVALUATORS_DIR.glob("*/*.json")):
        if path.parent.name == "fixtures":
            continue
        doc = load_json(path)
        if doc.get("kind") == "evaluator-manifest":
            manifests.append((path, doc))
    manifests.sort(key=lambda item: item[1].get("id", ""))
    return manifests


def _version_key(version):
    parts = []
    for part in str(version).split("."):
        try:
            parts.append(int(part))
        except ValueError:
            parts.append(-1)
    return tuple(parts)


def active_evaluator_manifests():
    """Return the active approved manifest per evaluator id (highest version).

    Only status == "approved" manifests are active. Candidate, retired, and
    superseded versions are retained for lineage/rejection evidence but are not
    selected as active evaluators.
    """
    by_id = {}
    for _path, doc in list_evaluator_manifests():
        if doc.get("status") != "approved":
            continue
        current = by_id.get(doc.get("id"))
        if current is None or _version_key(doc.get("version")) > _version_key(
            current.get("version")
        ):
            by_id[doc.get("id")] = doc
    return [(EVALUATORS_DIR / doc["id"] / f"{doc['version']}.json", doc) for doc in by_id.values()]


def load_evaluator_manifest(evaluator_id, version=None):
    if version is None:
        candidates = sorted((EVALUATORS_DIR / evaluator_id).glob("*.json"))
        if not candidates:
            raise ManifestError(
                f"no evaluator manifest found for {evaluator_id} under {EVALUATORS_DIR}"
            )
        docs = []
        for path in candidates:
            doc = load_json(path)
            if doc.get("kind") == "evaluator-manifest":
                docs.append((path, doc))
        if not docs:
            raise ManifestError(
                f"no evaluator manifest found for {evaluator_id} under {EVALUATORS_DIR}"
            )
        approved = [
            (path, doc) for path, doc in docs if doc.get("status") == "approved"
        ]
        pool = approved or docs
        if len(pool) > 1:
            versions = ", ".join(doc.get("version", path.stem) for path, doc in pool)
            raise ManifestError(
                f"multiple versions for {evaluator_id} ({versions}); specify --version"
            )
        path = pool[0][0]
    else:
        path = EVALUATORS_DIR / evaluator_id / f"{version}.json"
    if not path.is_file():
        raise ManifestError(f"evaluator manifest not found: {path}")
    doc = load_json(path)
    if doc.get("kind") != "evaluator-manifest":
        raise ManifestError(f"{path}: not an evaluator-manifest")
    return doc


def verify_manifest(manifest):
    """Return a list of verification errors for a manifest and its criterion."""
    errors = []
    label = manifest.get("id", "<unknown>")
    expected_own = compute_content_hash(manifest)
    if manifest.get("content_hash") != expected_own:
        errors.append(
            f"{label}: manifest content_hash mismatch "
            f"(recorded {manifest.get('content_hash')}, computed {expected_own})"
        )

    criterion_ref = manifest.get("criterion", {})
    ref = criterion_ref.get("ref")
    version = criterion_ref.get("version")
    recorded_hash = criterion_ref.get("content_hash")
    try:
        criterion = load_criterion(ref, version)
    except ManifestError as exc:
        errors.append(f"{label}: {exc}")
        return errors

    if criterion.get("id") != ref:
        errors.append(f"{label}: criterion id mismatch ({criterion.get('id')} != {ref})")
    if criterion.get("version") != version:
        errors.append(
            f"{label}: criterion version mismatch ({criterion.get('version')} != {version})"
        )
    computed_criterion_hash = compute_content_hash(criterion)
    if criterion.get("content_hash") != computed_criterion_hash:
        errors.append(
            f"{label}: criterion artifact hash is stale "
            f"({criterion.get('content_hash')} != {computed_criterion_hash})"
        )
    if recorded_hash != computed_criterion_hash:
        errors.append(
            f"{label}: manifest criterion content_hash mismatch "
            f"(recorded {recorded_hash}, computed {computed_criterion_hash})"
        )
    if criterion.get("status") != "approved":
        errors.append(
            f"{label}: criterion {ref}@{version} status is "
            f"{criterion.get('status')!r}, expected 'approved'"
        )

    outcomes = manifest.get("outputs", {}).get("outcome_enum", [])
    if sorted(outcomes) != sorted(
        ["passed", "failed", "not-applicable", "not-evaluated", "unavailable"]
    ):
        errors.append(f"{label}: outputs.outcome_enum must contain the five outcomes")
    if manifest.get("outputs", {}).get("limitations", {}).get("must_report") is not True:
        errors.append(f"{label}: outputs.limitations.must_report must be true")
    return errors


def verify_all():
    errors = []
    manifests = list_evaluator_manifests()
    for path, manifest in manifests:
        for error in verify_manifest(manifest):
            errors.append(f"{path.relative_to(FRAMEWORK_ROOT)}: {error}")
    return manifests, errors
