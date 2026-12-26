"""Portable consumption contract for approved evaluation capability (#25).

This module implements a language/runtime-neutral JSON-in/JSON-out contract
over the existing Python 3 stdlib reference evaluator runtime. It requires no
framework service, no agent runtime, and no caller credentials: external
callers invoke the CLI, pass a pinned revision and approved configuration
reference, and receive traceable results plus explicit structured errors.

Actions:
  discover  list applicable criteria and approved evaluator versions/hashes
  evaluate  evaluate a pinned revision (or explicit target tree) with the
            approved evaluator configuration and return provenance-rich results
  retrieve  retrieve traceable results/evidence from an evaluation envelope or
            recorded evaluation-run artifact

Structured error categories (non-zero CLI exit codes):
  invalid-request   -> INVALID_REQUEST     (2)
  scope             -> SCOPE_ERROR         (3)
  missing-evidence  -> MISSING_EVIDENCE    (4)
  access-denied     -> ACCESS_DENIED       (5)
  execution-failure -> EXECUTION_FAILURE   (6)
"""

import errno
import hashlib
import json
import os
import tempfile
from pathlib import Path, PurePosixPath

from .baseline import (
    DEFAULT_BASELINE_ID,
    DEFAULT_BASELINE_VERSION,
    DEFAULT_REPOSITORY,
    _normalize_result_target,
    extract_pinned_revision,
    resolve_commit,
)
from .manifests import (
    FRAMEWORK_ROOT,
    ManifestError,
    active_evaluator_manifests,
    compute_content_hash,
    load_criterion,
    load_evaluator_manifest,
    verify_manifest,
)
from .runner import _run_manifest
from .target import TargetTree, resolve_revision

CONTRACT = "software-fitness-portability/1.0"

EXIT_CODES = {
    "invalid-request": 2,
    "scope": 3,
    "missing-evidence": 4,
    "access-denied": 5,
    "execution-failure": 6,
}

ERROR_CODES = {
    "invalid-request": "INVALID_REQUEST",
    "scope": "SCOPE_ERROR",
    "missing-evidence": "MISSING_EVIDENCE",
    "access-denied": "ACCESS_DENIED",
    "execution-failure": "EXECUTION_FAILURE",
}

EXCLUDED_SCOPE_SEGMENTS = {
    "tests",
    "test",
    "fixtures",
    "generated",
    "vendored",
    "vendor",
    "third_party",
    "docs",
    "snapshots",
}

OUTCOMES = ["passed", "failed", "not-applicable", "not-evaluated", "unavailable"]


class PortabilityError(Exception):
    """Structured error returned as a JSON payload with a non-zero exit code."""

    def __init__(self, category, message, details=None):
        if category not in EXIT_CODES:
            raise ValueError(f"unknown portability error category: {category}")
        super().__init__(message)
        self.category = category
        self.code = ERROR_CODES[category]
        self.exit_code = EXIT_CODES[category]
        self.message = str(message)
        self.details = dict(details or {})


def _err(category, message, **details):
    return PortabilityError(category, message, details)


def _sha256_json(obj):
    payload = json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return "sha256:" + hashlib.sha256(payload).hexdigest()


def artifact_ref(doc):
    return {
        "ref": doc["id"],
        "version": doc["version"],
        "content_hash": doc["content_hash"],
    }


def _load_json_file(path, label):
    path = Path(path)
    if not path.exists():
        raise _err(
            "missing-evidence",
            f"{label} artifact not found: {path}",
            artifact=label,
            path=str(path),
        )
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except PermissionError as exc:
        raise _err(
            "access-denied",
            f"permission denied reading {label}: {path}",
            artifact=label,
            path=str(path),
            reason=str(exc),
        ) from exc
    except OSError as exc:
        if exc.errno in (errno.EACCES, errno.EPERM):
            raise _err(
                "access-denied",
                f"permission denied reading {label}: {path}",
                artifact=label,
                path=str(path),
                reason=str(exc),
            ) from exc
        raise _err(
            "execution-failure",
            f"cannot read {label}: {exc}",
            artifact=label,
            path=str(path),
        ) from exc
    except json.JSONDecodeError as exc:
        raise _err(
            "execution-failure",
            f"invalid JSON in {label}: {path}",
            artifact=label,
            path=str(path),
            reason=str(exc),
        ) from exc


def load_baseline(baseline_id=DEFAULT_BASELINE_ID, baseline_version=DEFAULT_BASELINE_VERSION):
    path = FRAMEWORK_ROOT / "baselines" / baseline_id / f"{baseline_version}.json"
    doc = _load_json_file(path, "baseline-manifest")
    if doc.get("kind") != "baseline-manifest":
        raise _err(
            "missing-evidence",
            f"artifact is not a baseline-manifest: {path}",
            artifact="baseline-manifest",
            path=str(path),
        )
    expected = compute_content_hash(doc)
    if doc.get("content_hash") != expected:
        raise _err(
            "execution-failure",
            f"baseline manifest content hash mismatch: {baseline_id}@{baseline_version}",
            artifact="baseline-manifest",
            recorded=doc.get("content_hash"),
            computed=expected,
        )
    return doc


def load_approved_configuration(
    baseline_id=DEFAULT_BASELINE_ID, baseline_version=DEFAULT_BASELINE_VERSION
):
    """Load and verify the approved baseline configuration and evaluator set."""
    baseline = load_baseline(baseline_id, baseline_version)
    manifests = []
    criteria_by_ref = {}
    for entry in baseline.get("evaluator_set") or []:
        ref = entry.get("ref")
        version = entry.get("version")
        expected_hash = entry.get("content_hash")
        try:
            manifest = load_evaluator_manifest(ref, version)
        except ManifestError as exc:
            raise _err(
                "missing-evidence",
                f"approved evaluator manifest not found: {ref}@{version}",
                evaluator=ref,
                version=version,
                reason=str(exc),
            ) from exc
        errors = verify_manifest(manifest)
        if errors:
            raise _err(
                "execution-failure",
                f"approved evaluator manifest failed verification: {ref}@{version}",
                evaluator=ref,
                version=version,
                errors=errors,
            )
        if manifest.get("content_hash") != expected_hash:
            raise _err(
                "execution-failure",
                f"approved evaluator hash does not match baseline pin: {ref}@{version}",
                evaluator=ref,
                version=version,
                expected=expected_hash,
                actual=manifest.get("content_hash"),
            )
        manifests.append(manifest)
        crit_ref = manifest["criterion"]
        key = (crit_ref["ref"], crit_ref["version"])
        if key not in criteria_by_ref:
            criterion = load_criterion(*key)
            criteria_by_ref[key] = criterion
        else:
            criterion = criteria_by_ref[key]
        if criterion.get("content_hash") != crit_ref.get("content_hash"):
            raise _err(
                "execution-failure",
                f"approved criterion hash does not match evaluator pin: {key[0]}@{key[1]}",
                criterion=key[0],
                version=key[1],
            )
    manifests.sort(key=lambda doc: doc["id"])
    criteria = [
        criteria_by_ref[key] for key in sorted(criteria_by_ref, key=lambda k: k[0])
    ]
    return baseline, manifests, criteria


def _evaluator_refs(manifests):
    return [artifact_ref(doc) for doc in manifests]


def _criterion_refs(criteria):
    return [artifact_ref(doc) for doc in criteria]


def discover(
    baseline_id=DEFAULT_BASELINE_ID,
    baseline_version=DEFAULT_BASELINE_VERSION,
):
    """Return applicable criteria and approved evaluator versions/hashes."""
    baseline, manifests, criteria = load_approved_configuration(
        baseline_id, baseline_version
    )
    evaluator_refs = _evaluator_refs(manifests)
    criterion_refs = _criterion_refs(criteria)
    approved_configuration = {
        "baseline": artifact_ref(baseline),
        "evaluators": evaluator_refs,
        "criteria": criterion_refs,
        "exception_config": None,
    }
    return {
        "contract": CONTRACT,
        "action": "discover",
        "ok": True,
        "baseline": artifact_ref(baseline),
        "approved_configuration": approved_configuration,
        "criteria": [
            {
                "ref": doc["id"],
                "version": doc["version"],
                "content_hash": doc["content_hash"],
                "title": doc.get("title", ""),
                "direction": doc.get("direction", ""),
                "status": doc.get("status"),
            }
            for doc in criteria
        ],
        "evaluators": [
            {
                "ref": doc["id"],
                "version": doc["version"],
                "content_hash": doc["content_hash"],
                "evaluator_kind": doc.get("evaluator_kind"),
                "status": doc.get("status"),
                "criterion": dict(doc["criterion"]),
                "entrypoint": doc.get("implementation", {}).get("entrypoint", ""),
            }
            for doc in manifests
        ],
        "discovery_digest": _sha256_json(
            {
                "baseline": artifact_ref(baseline),
                "criteria": criterion_refs,
                "evaluators": evaluator_refs,
            }
        ),
    }


def _check_readable_tree(root, label="target"):
    """Raise ACCESS_DENIED if any path under root cannot be listed/read."""
    root = Path(root)
    if not root.exists():
        raise _err(
            "missing-evidence",
            f"{label} path does not exist: {root}",
            path=str(root),
        )
    if root.is_file():
        files = [root]
        directories = []
    else:
        files = []
        directories = [root]

        def _on_error(exc):
            raise exc

        try:
            for dirpath, dirnames, filenames in os.walk(root, onerror=_on_error):
                directories.append(Path(dirpath))
                for name in filenames:
                    files.append(Path(dirpath) / name)
        except PermissionError as exc:
            raise _err(
                "access-denied",
                f"permission denied reading {label}: {exc}",
                path=str(root),
                reason=str(exc),
            ) from exc
        except OSError as exc:
            if exc.errno in (errno.EACCES, errno.EPERM):
                raise _err(
                    "access-denied",
                    f"permission denied reading {label}: {exc}",
                    path=str(root),
                    reason=str(exc),
                ) from exc
            raise _err(
                "execution-failure",
                f"cannot read {label}: {exc}",
                path=str(root),
            ) from exc
    for path in files:
        try:
            with path.open("rb"):
                pass
        except PermissionError as exc:
            rel = path.relative_to(root).as_posix() if root.is_dir() else path.name
            raise _err(
                "access-denied",
                f"permission denied reading {label} file {rel!r}",
                path=rel,
                operation="read-target",
                reason="permission denied",
            ) from exc
        except OSError as exc:
            if exc.errno in (errno.EACCES, errno.EPERM):
                rel = path.relative_to(root).as_posix() if root.is_dir() else path.name
                raise _err(
                    "access-denied",
                    f"permission denied reading {label} file {rel!r}",
                    path=rel,
                    operation="read-target",
                    reason="permission denied",
                ) from exc
            raise _err(
                "execution-failure",
                f"cannot read {label} file: {exc}",
                path=str(path),
            ) from exc
    for directory in directories:
        try:
            with os.scandir(directory) as entries:
                for _ in entries:
                    pass
        except PermissionError as exc:
            raise _err(
                "access-denied",
                f"permission denied listing {label}: {exc}",
                path=str(root),
                reason=str(exc),
            ) from exc
        except OSError as exc:
            if exc.errno in (errno.EACCES, errno.EPERM):
                raise _err(
                    "access-denied",
                    f"permission denied listing {label}: {exc}",
                    path=str(root),
                    reason=str(exc),
                ) from exc


def _validate_scope(scope, root, require_framework_root=True):
    raw = str(scope or "").strip().replace("\\", "/")
    if not raw:
        raise _err("scope", "requested scope path is empty")
    posix = PurePosixPath(raw)
    if posix.is_absolute() or raw.startswith("~"):
        raise _err(
            "scope",
            f"requested scope must be repository-relative: {raw}",
            scope=raw,
        )
    parts = posix.parts
    if any(part == ".." for part in parts):
        raise _err(
            "scope",
            f"requested scope escapes the repository: {raw}",
            scope=raw,
        )
    if require_framework_root and (not parts or parts[0] != "framework"):
        raise _err(
            "scope",
            f"requested scope is outside approved framework/** scope: {raw}",
            scope=raw,
            approved_scope="framework/**",
        )
    excluded = sorted(part for part in parts if part in EXCLUDED_SCOPE_SEGMENTS)
    if excluded:
        raise _err(
            "scope",
            f"requested scope is excluded from the approved evaluation scope: {raw}",
            scope=raw,
            excluded_segments=excluded,
        )
    candidate = Path(root) / posix
    if not candidate.exists():
        raise _err(
            "scope",
            f"requested scope path does not exist at the pinned revision: {raw}",
            scope=raw,
        )
    try:
        tree = TargetTree(candidate)
    except FileNotFoundError as exc:
        raise _err(
            "scope",
            f"requested scope path does not exist at the pinned revision: {raw}",
            scope=raw,
        ) from exc
    except PermissionError as exc:
        raise _err(
            "access-denied",
            f"permission denied reading requested scope: {raw}",
            scope=raw,
            reason=str(exc),
        ) from exc
    if not tree.has_any_source():
        raise _err(
            "scope",
            f"requested scope contains no in-scope source files: {raw}",
            scope=raw,
        )
    return candidate


def _load_exception_config(config_path):
    if not config_path:
        return None, None
    path = Path(config_path)
    if not path.exists():
        raise _err(
            "missing-evidence",
            f"evaluation config not found: {path}",
            artifact="evaluation-config",
            path=str(path),
        )
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except PermissionError as exc:
        raise _err(
            "access-denied",
            f"permission denied reading evaluation config: {path}",
            path=str(path),
            reason=str(exc),
        ) from exc
    except OSError as exc:
        if exc.errno in (errno.EACCES, errno.EPERM):
            raise _err(
                "access-denied",
                f"permission denied reading evaluation config: {path}",
                path=str(path),
                reason=str(exc),
            ) from exc
        raise _err(
            "execution-failure",
            f"cannot read evaluation config: {exc}",
            path=str(path),
        ) from exc
    except json.JSONDecodeError as exc:
        raise _err(
            "execution-failure",
            f"invalid JSON in evaluation config: {path}",
            path=str(path),
            reason=str(exc),
        ) from exc
    if not isinstance(doc, dict):
        raise _err(
            "execution-failure",
            "evaluation config must be a JSON object",
            path=str(path),
        )
    return doc, {
        "path": str(config_path),
        "content_hash": compute_content_hash(doc),
    }


def _signature(results):
    signature = []
    for result in sorted(results, key=lambda item: item["criterion"]["ref"]):
        evidence = result.get("evidence") or []
        signature.append(
            {
                "criterion": dict(result["criterion"]),
                "evaluator": dict(result["evaluator"]),
                "status": result["outcome"],
                "evidence_count": len(evidence),
                "evidence_digest": _sha256_json(evidence),
            }
        )
    return signature


def _statuses(signature):
    return {
        item["criterion"]["ref"]: item["status"]
        for item in sorted(signature, key=lambda x: x["criterion"]["ref"])
    }


def _evidence_count(results):
    return sum(len(result.get("evidence") or []) for result in results)


def _aggregate_scope(results):
    paths = set()
    excluded = set()
    for result in results:
        scope = result.get("scope") or {}
        paths.update(scope.get("paths") or [])
        excluded.update(scope.get("excluded") or [])
    return {
        "description": (
            "Approved baseline scope: hand-written Python source files at the "
            "pinned revision; excluded test files, fixtures, generated or "
            "vendored code, configuration and documentation files."
        ),
        "paths": sorted(paths),
        "excluded": sorted(excluded),
    }


def evaluate(
    repo=".",
    revision=None,
    target=None,
    scope=None,
    config=None,
    baseline_id=DEFAULT_BASELINE_ID,
    baseline_version=DEFAULT_BASELINE_VERSION,
):
    """Evaluate a pinned revision (or target tree) with approved configuration."""
    baseline, manifests, criteria = load_approved_configuration(
        baseline_id, baseline_version
    )
    config_doc, config_info = _load_exception_config(config)
    if target is not None and not revision and not repo:
        revision = None

    extraction_tmp = None
    try:
        if target is not None:
            root = Path(target)
            _check_readable_tree(root, label="target")
            try:
                revision_info = resolve_revision(root, revision)
            except PermissionError as exc:
                raise _err(
                    "access-denied",
                    f"permission denied reading target: {exc}",
                    reason=str(exc),
                ) from exc
            except OSError as exc:
                if exc.errno in (errno.EACCES, errno.EPERM):
                    raise _err(
                        "access-denied",
                        f"permission denied reading target: {exc}",
                        reason=str(exc),
                    ) from exc
                raise _err(
                    "execution-failure",
                    f"cannot determine target revision: {exc}",
                ) from exc
            marker = str(root)
        else:
            if not revision:
                raise _err(
                    "invalid-request",
                    "pinned revision is required when evaluating a repository",
                )
            repo_path = Path(repo or ".")
            _check_readable_tree(repo_path, label="repository")
            try:
                sha = resolve_commit(repo_path, revision)
            except PermissionError as exc:
                raise _err(
                    "access-denied",
                    f"permission denied reading repository: {exc}",
                    reason=str(exc),
                ) from exc
            except ValueError as exc:
                raise _err(
                    "execution-failure",
                    f"cannot resolve pinned revision: {exc}",
                    revision=str(revision),
                ) from exc
            extraction_tmp = tempfile.TemporaryDirectory(
                prefix="software-fitness-portable-"
            )
            try:
                sha = extract_pinned_revision(repo_path, sha, extraction_tmp.name)
            except PermissionError as exc:
                raise _err(
                    "access-denied",
                    f"permission denied extracting pinned revision: {exc}",
                    revision=sha,
                    reason=str(exc),
                ) from exc
            except OSError as exc:
                if exc.errno in (errno.EACCES, errno.EPERM):
                    raise _err(
                        "access-denied",
                        f"permission denied extracting pinned revision: {exc}",
                        revision=sha,
                        reason=str(exc),
                    ) from exc
                raise _err(
                    "execution-failure",
                    f"cannot extract pinned revision: {exc}",
                    revision=sha,
                ) from exc
            except ValueError as exc:
                raise _err(
                    "execution-failure",
                    f"cannot extract pinned revision: {exc}",
                    revision=sha,
                ) from exc
            root = Path(extraction_tmp.name)
            revision_info = {
                "revision": sha,
                "revision_type": "git-commit",
                "dirty": False,
            }
            marker = str(root)

        if scope is not None:
            target_root = _validate_scope(scope, root, require_framework_root=True)
        else:
            target_root = root

        if not target_root.exists():
            raise _err(
                "missing-evidence",
                f"evaluation target does not exist: {target_root}",
            )
        _check_readable_tree(target_root, label="evaluation target")

        results = []
        try:
            for manifest in manifests:
                try:
                    result = _run_manifest(
                        manifest,
                        target_root,
                        revision=revision_info["revision"],
                        config=config_doc,
                    )
                except PermissionError as exc:
                    raise _err(
                        "access-denied",
                        f"permission denied during evaluation: {exc}",
                        evaluator=manifest["id"],
                        reason=str(exc),
                    ) from exc
                except FileNotFoundError as exc:
                    raise _err(
                        "missing-evidence",
                        f"evaluation evidence input missing: {exc}",
                        evaluator=manifest["id"],
                    ) from exc
                except ManifestError as exc:
                    raise _err(
                        "execution-failure",
                        f"evaluator execution failed: {exc}",
                        evaluator=manifest["id"],
                    ) from exc
                results.append(result)
        except PortabilityError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise _err(
                "execution-failure",
                f"evaluator execution failed: {exc}",
                reason=str(exc),
            ) from exc

        results = _normalize_result_target(results, marker)
        evaluator_refs = _evaluator_refs(manifests)
        criterion_refs = _criterion_refs(criteria)
        signature = _signature(results)
        return {
            "contract": CONTRACT,
            "action": "evaluate",
            "ok": True,
            "provenance": {
                "contract": CONTRACT,
                "revision": dict(revision_info),
                "baseline": artifact_ref(baseline),
                "evaluation_configuration": {
                    "baseline": artifact_ref(baseline),
                    "evaluators": evaluator_refs,
                    "criteria": criterion_refs,
                    "exception_config": config_info,
                },
                "evaluator_set": evaluator_refs,
                "criteria": criterion_refs,
            },
            "scope": _aggregate_scope(results),
            "results": results,
            "findings_signature": signature,
            "findings_signature_hash": _sha256_json(signature),
            "statuses": _statuses(signature),
            "evidence_count": _evidence_count(results),
        }
    finally:
        if extraction_tmp is not None:
            extraction_tmp.cleanup()


def _envelope_from_evaluation_run(doc, source):
    findings = doc.get("findings") or []
    if not findings:
        raise _err(
            "missing-evidence",
            "evaluation-run artifact contains no findings evidence",
            source=source,
        )
    criteria = {}
    evaluators = {}
    signature = []
    for finding in sorted(findings, key=lambda f: f["criterion"]["ref"]):
        criterion = dict(finding["criterion"])
        evaluator = dict(finding["evaluator"])
        criteria[(criterion["ref"], criterion["version"])] = criterion
        evaluators[(evaluator["ref"], evaluator["version"])] = evaluator
        evidence = finding.get("evidence") or []
        signature.append(
            {
                "criterion": criterion,
                "evaluator": evaluator,
                "status": finding.get("status"),
                "evidence_count": len(evidence),
                "evidence_digest": _sha256_json(evidence),
            }
        )
    baseline_ref = (doc.get("evaluation_conditions") or {}).get("baseline_ref")
    subject = doc.get("subject") or {}
    if not baseline_ref or not subject.get("revision"):
        raise _err(
            "missing-evidence",
            "evaluation-run artifact is missing baseline_ref or pinned revision provenance",
            source=source,
        )
    provenance = {
        "contract": CONTRACT,
        "revision": {
            "revision": subject.get("revision"),
            "revision_type": subject.get("revision_type", "git-commit"),
            "dirty": bool(subject.get("dirty", False)),
        },
        "baseline": dict(baseline_ref),
        "evaluation_configuration": {
            "baseline": dict(baseline_ref),
            "evaluators": [evaluators[k] for k in sorted(evaluators)],
            "criteria": [criteria[k] for k in sorted(criteria)],
            "exception_config": None,
        },
        "evaluator_set": [evaluators[k] for k in sorted(evaluators)],
        "criteria": [criteria[k] for k in sorted(criteria)],
    }
    return {
        "contract": CONTRACT,
        "action": "retrieve",
        "ok": True,
        "source": source,
        "provenance": provenance,
        "provenance_complete": True,
        "findings": findings,
        "results": [],
        "findings_signature": signature,
        "findings_signature_hash": _sha256_json(signature),
        "statuses": _statuses(signature),
        "evidence_count": _evidence_count(findings),
    }


def retrieve(input_path=None, run_id=None, run_version="0.1.0"):
    """Retrieve traceable results/evidence from a saved evaluation artifact."""
    if input_path:
        path = Path(input_path)
        doc = _load_json_file(path, "evaluation-results")
        source = {"kind": "file", "path": str(input_path)}
    elif run_id:
        path = FRAMEWORK_ROOT / "runs" / run_id / f"{run_version}.json"
        doc = _load_json_file(path, "evaluation-run")
        source = {"kind": "evaluation-run", "id": run_id, "version": run_version}
    else:
        raise _err(
            "invalid-request",
            "retrieve requires either input path or run_id",
        )

    if isinstance(doc, dict) and doc.get("kind") == "evaluation-run":
        return _envelope_from_evaluation_run(doc, source)

    if not (
        isinstance(doc, dict)
        and doc.get("contract") == CONTRACT
        and doc.get("action") == "evaluate"
        and doc.get("ok") is True
    ):
        raise _err(
            "missing-evidence",
            "results artifact is not a valid portability evaluation envelope",
            source=source,
        )
    provenance = doc.get("provenance")
    results = doc.get("results")
    signature = doc.get("findings_signature")
    if not provenance or not results or not signature:
        raise _err(
            "missing-evidence",
            "results artifact is missing provenance, results, or findings signature",
            source=source,
        )
    required_provenance = ("revision", "baseline", "evaluator_set", "criteria")
    missing = [key for key in required_provenance if not provenance.get(key)]
    if missing:
        raise _err(
            "missing-evidence",
            "results artifact is missing required provenance fields",
            source=source,
            missing_fields=missing,
        )
    return {
        "contract": CONTRACT,
        "action": "retrieve",
        "ok": True,
        "source": source,
        "provenance": provenance,
        "provenance_complete": True,
        "scope": doc.get("scope"),
        "results": results,
        "findings_signature": signature,
        "findings_signature_hash": doc.get("findings_signature_hash")
        or _sha256_json(signature),
        "statuses": doc.get("statuses") or _statuses(signature),
        "evidence_count": doc.get("evidence_count", _evidence_count(results)),
    }


def _ref_map(refs):
    return {
        (ref.get("ref"), ref.get("version")): ref.get("content_hash")
        for ref in refs or []
    }


def _provenance_complete(envelope):
    provenance = envelope.get("provenance") or {}
    revision = provenance.get("revision") or {}
    baseline = provenance.get("baseline") or {}
    evaluator_set = provenance.get("evaluator_set") or []
    criteria = provenance.get("criteria") or []
    if not revision.get("revision"):
        return False
    if not baseline.get("ref") or not baseline.get("version") or not baseline.get("content_hash"):
        return False
    if not evaluator_set or not criteria:
        return False
    for ref in evaluator_set + criteria:
        if not (ref.get("ref") and ref.get("version") and ref.get("content_hash")):
            return False
    return True


def compare_evaluations(first, second):
    """Compare two evaluation envelopes for comparable outcomes and evidence."""
    prov_a = first.get("provenance") or {}
    prov_b = second.get("provenance") or {}
    sig_a = first.get("findings_signature") or []
    sig_b = second.get("findings_signature") or []
    statuses_a = first.get("statuses") or _statuses(sig_a)
    statuses_b = second.get("statuses") or _statuses(sig_b)
    ev_a = _ref_map(prov_a.get("evaluator_set"))
    ev_b = _ref_map(prov_b.get("evaluator_set"))
    crit_a = _ref_map(prov_a.get("criteria"))
    crit_b = _ref_map(prov_b.get("criteria"))
    rev_a = (prov_a.get("revision") or {}).get("revision")
    rev_b = (prov_b.get("revision") or {}).get("revision")
    baseline_a = prov_a.get("baseline") or {}
    baseline_b = prov_b.get("baseline") or {}
    hash_a = first.get("findings_signature_hash") or _sha256_json(sig_a)
    hash_b = second.get("findings_signature_hash") or _sha256_json(sig_b)
    evidence_a = first.get("evidence_count", _evidence_count(first.get("results") or []))
    evidence_b = second.get("evidence_count", _evidence_count(second.get("results") or []))
    complete_a = _provenance_complete(first)
    complete_b = _provenance_complete(second)

    checks = [
        {
            "id": "same_revision",
            "passed": bool(rev_a) and rev_a == rev_b,
            "detail": f"{rev_a} == {rev_b}",
        },
        {
            "id": "same_baseline_configuration",
            "passed": baseline_a == baseline_b and bool(baseline_a),
            "detail": (
                f"{baseline_a.get('ref')}@{baseline_a.get('version')} "
                f"{baseline_a.get('content_hash')}"
            ),
        },
        {
            "id": "same_evaluator_versions_and_hashes",
            "passed": ev_a == ev_b and bool(ev_a),
            "detail": f"{len(ev_a)} approved evaluator refs match",
        },
        {
            "id": "same_criterion_versions_and_hashes",
            "passed": crit_a == crit_b and bool(crit_a),
            "detail": f"{len(crit_a)} approved criterion refs match",
        },
        {
            "id": "same_findings_signature",
            "passed": sig_a == sig_b and bool(sig_a) and hash_a == hash_b,
            "detail": f"findings_signature_hash {hash_a}",
        },
        {
            "id": "same_statuses",
            "passed": statuses_a == statuses_b and bool(statuses_a),
            "detail": json.dumps(statuses_a, sort_keys=True),
        },
        {
            "id": "same_evidence_digest",
            "passed": evidence_a == evidence_b
            and [s["evidence_digest"] for s in sig_a] == [s["evidence_digest"] for s in sig_b],
            "detail": f"{evidence_a} evidence items match",
        },
        {
            "id": "explicit_provenance_complete",
            "passed": complete_a and complete_b,
            "detail": "revision, baseline, evaluator, criterion refs+versions+hashes present",
        },
    ]
    return {
        "comparable": all(check["passed"] for check in checks),
        "checks": checks,
        "findings_signature": sig_a,
        "findings_signature_hash": hash_a,
        "statuses": statuses_a,
        "evaluator_set": prov_a.get("evaluator_set") or [],
        "criteria": prov_a.get("criteria") or [],
        "evidence_count": evidence_a,
    }


def error_payload(action, exc):
    if not isinstance(exc, PortabilityError):
        exc = PortabilityError("execution-failure", str(exc))
    return {
        "contract": CONTRACT,
        "action": action or "unknown",
        "ok": False,
        "error": {
            "category": exc.category,
            "code": exc.code,
            "message": exc.message,
            "details": exc.details,
            "exit_code": exc.exit_code,
        },
    }


def dispatch_request(request):
    """Dispatch a JSON request document to discover/evaluate/retrieve."""
    if not isinstance(request, dict):
        raise _err("invalid-request", "request must be a JSON object")
    action = request.get("action")
    if action == "discover":
        return discover(
            baseline_id=request.get("baseline_id", DEFAULT_BASELINE_ID),
            baseline_version=request.get("baseline_version", DEFAULT_BASELINE_VERSION),
        )
    if action == "evaluate":
        return evaluate(
            repo=request.get("repo", "."),
            revision=request.get("revision"),
            target=request.get("target"),
            scope=request.get("scope"),
            config=request.get("config"),
            baseline_id=request.get("baseline_id", DEFAULT_BASELINE_ID),
            baseline_version=request.get("baseline_version", DEFAULT_BASELINE_VERSION),
        )
    if action == "retrieve":
        return retrieve(
            input_path=request.get("input"),
            run_id=request.get("run_id"),
            run_version=request.get("run_version", "0.1.0"),
        )
    raise _err(
        "invalid-request",
        f"unknown or missing action: {action!r}",
        allowed_actions=["discover", "evaluate", "retrieve"],
    )
