#!/usr/bin/env python3
"""Scan a code repository with approved Software Fitness criteria and evaluators.

Input is a repository: a local directory (default: current directory) or a
GitHub repository given as `owner/repo`, `github.com/owner/repo`, or a
`https://github.com/owner/repo[.git][/tree/<ref>]` URL. Public GitHub
repositories are fetched with the Python standard library (no third-party
dependencies, no credentials required; set GITHUB_TOKEN/GH_TOKEN or --token for
higher API rate limits).

Every approved evaluator (latest approved version per evaluator id, across all
six dimensions) is run on the pinned revision and reported with criterion /
evaluator versions + content hashes, evidence, limitations, and explicit
five-value statuses. No aggregate score is produced.

Exit codes:
  0  scan completed
  1  execution / input error
  2  scan completed and a finding matched --fail-on
"""

import argparse
import json
import os
import re
import shutil
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from framework.runtime.contract import to_sarif_many  # noqa: E402
from framework.runtime.evaluation_api import (  # noqa: E402
    TargetTree,
    active_evaluator_manifests,
    resolve_revision,
    run_all,
)

SCAN_CONTRACT = "software-fitness-scan/1.0"
DIMENSIONS = (
    "code-quality",
    "performance",
    "architecture-fitness",
    "evolvability",
    "usability",
    "quality-assurance",
)
STATUSES = ("passed", "failed", "not-applicable", "not-evaluated", "unavailable")
GITHUB_URL_RE = re.compile(
    r"^(?:https?://)?(?:www\.)?github\.com/"
    r"(?P<owner>[^/\s]+)/(?P<repo>[^/\s#?]+?)(?:\.git)?"
    r"(?:/tree/(?P<ref>[^/\s#?]+))?/?(?:[#?].*)?$",
    re.IGNORECASE,
)
GITHUB_SCP_RE = re.compile(
    r"^git@github\.com:(?P<owner>[^/]+)/(?P<repo>.+?)(?:\.git)?$",
    re.IGNORECASE,
)
GITHUB_SHORT_RE = re.compile(
    r"^(?P<owner>[A-Za-z0-9][A-Za-z0-9_.-]*)/(?P<repo>[A-Za-z0-9][A-Za-z0-9_.-]*)$"
)
HEX_SHA_RE = re.compile(r"^[0-9a-f]{40}$|^[0-9a-f]{64}$")


class ScanError(Exception):
    """Input, fetch, or execution failure for a scan."""


def parse_github_target(value, ref_override=None):
    """Return {owner, repo, ref} when value names a GitHub repository, else None."""
    text = (value or "").strip()
    if not text:
        return None
    for pattern in (GITHUB_URL_RE, GITHUB_SCP_RE, GITHUB_SHORT_RE):
        match = pattern.match(text)
        if match:
            owner = match.group("owner")
            repo = match.group("repo")
            if repo.endswith(".git"):
                repo = repo[:-4]
            if ".." in owner or ".." in repo or not owner or not repo:
                return None
            ref = ref_override or match.groupdict().get("ref")
            return {"owner": owner, "repo": repo, "ref": ref}
    return None


def _github_json(url, token=None):
    headers = {
        "User-Agent": "software-fitness-scan",
        "Accept": "application/vnd.github+json",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 403:
            raise ScanError(
                "GitHub API refused the request (HTTP 403); rate limit may be "
                "exhausted. Set GITHUB_TOKEN/GH_TOKEN or pass --token."
            ) from exc
        if exc.code == 404:
            raise ScanError(f"GitHub repository or ref not found: {url}") from exc
        raise ScanError(f"GitHub API error (HTTP {exc.code}) for {url}") from exc
    except urllib.error.URLError as exc:
        raise ScanError(f"network error fetching {url}: {exc.reason}") from exc


def _download_tarball(owner, repo, ref, destination, token=None):
    url = f"https://codeload.github.com/{owner}/{repo}/tar.gz/{ref}"
    headers = {"User-Agent": "software-fitness-scan"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    archive = Path(destination) / "repo.tar.gz"
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            archive.write_bytes(response.read())
    except urllib.error.HTTPError as exc:
        raise ScanError(f"cannot download tarball for {owner}/{repo}@{ref}: HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise ScanError(f"network error downloading {owner}/{repo}@{ref}: {exc.reason}") from exc
    return archive


def _safe_extract(archive, destination):
    destination = Path(destination).resolve()
    with tarfile.open(archive, "r:gz") as tar:
        for member in tar.getmembers():
            parts = PurePosixPath(member.name).parts
            if not parts or member.name.startswith("/") or ".." in parts:
                raise ScanError(f"unsafe archive member path: {member.name}")
            rel = PurePosixPath(*parts[1:]) if len(parts) > 1 else None
            if rel is None or not rel.parts:
                continue
            target = (destination / rel).resolve()
            if destination not in target.parents and target != destination:
                raise ScanError(f"archive member escapes destination: {member.name}")
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
            elif member.isfile():
                target.parent.mkdir(parents=True, exist_ok=True)
                handle = tar.extractfile(member)
                if handle is not None:
                    target.write_bytes(handle.read())


def fetch_github(owner, repo, ref=None, token=None):
    """Fetch a GitHub repository snapshot into a temporary directory."""
    meta = _github_json(f"https://api.github.com/repos/{owner}/{repo}", token)
    default_branch = meta.get("default_branch") or "main"
    target_ref = ref or default_branch
    revision = target_ref if HEX_SHA_RE.match(target_ref) else None
    if revision is None:
        commit = _github_json(
            f"https://api.github.com/repos/{owner}/{repo}/commits/{target_ref}", token
        )
        revision = commit.get("sha") or target_ref
    temp_root = Path(tempfile.mkdtemp(prefix="software-fitness-scan-"))
    archive = _download_tarball(owner, repo, revision, temp_root, token)
    source_dir = temp_root / "repo"
    source_dir.mkdir(parents=True, exist_ok=True)
    _safe_extract(archive, source_dir)
    archive.unlink(missing_ok=True)
    return {
        "path": source_dir,
        "temp_root": temp_root,
        "source": "github",
        "repository": f"{owner}/{repo}",
        "owner": owner,
        "repo": repo,
        "requested_ref": target_ref,
        "default_branch": default_branch,
        "revision": revision,
        "url": f"https://github.com/{owner}/{repo}",
    }


def resolve_target(input_target, ref=None, token=None):
    """Resolve a local path or GitHub repository reference to a local directory."""
    text = (input_target or ".").strip() or "."
    local = Path(text).expanduser()
    if local.exists():
        if not local.is_dir():
            raise ScanError(f"target must be a repository directory: {text}")
        resolved = local.resolve()
        return {
            "path": resolved,
            "temp_root": None,
            "source": "local",
            "repository": None,
            "requested_ref": None,
            "revision": None,
            "url": None,
        }
    parsed = parse_github_target(text, ref_override=ref)
    if parsed is None:
        raise ScanError(
            f"target is neither an existing local directory nor a GitHub repository: {text}"
        )
    return fetch_github(parsed["owner"], parsed["repo"], parsed["ref"], token)


def criterion_dimension(criterion_ref):
    parts = (criterion_ref or "").split(".")
    if len(parts) >= 3 and parts[0] == "criterion":
        return parts[1] if parts[1] in DIMENSIONS else "other"
    return "other"


def select_manifests(evaluator_ids=None, dimensions=None):
    selected = []
    wanted_ids = set(evaluator_ids or [])
    wanted_dims = set(dimensions or [])
    for path, manifest in active_evaluator_manifests():
        criterion_ref = (manifest.get("criterion") or {}).get("ref", "")
        if wanted_ids and manifest.get("id") not in wanted_ids:
            continue
        if wanted_dims and criterion_dimension(criterion_ref) not in wanted_dims:
            continue
        selected.append((path, manifest))
    selected.sort(key=lambda item: item[1].get("id", ""))
    return selected


def load_config_doc(config_path):
    if not config_path:
        return None
    path = Path(config_path).expanduser()
    if not path.is_file():
        raise ScanError(f"config file not found: {config_path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ScanError(f"config is not valid JSON: {config_path}: {exc}") from exc


def scan_repository(input_target=".", ref=None, scope=None, config=None,
                    evaluator_ids=None, dimensions=None, token=None):
    """Run all selected approved evaluators on the target repository."""
    resolved = resolve_target(input_target, ref=ref, token=token)
    repo_root = resolved["path"]
    try:
        revision_info = resolve_revision(repo_root, resolved.get("revision"))
        scan_path = repo_root
        if scope:
            candidate = (repo_root / scope).resolve()
            if repo_root not in candidate.parents and candidate != repo_root:
                raise ScanError(f"scope escapes the repository root: {scope}")
            if not candidate.exists():
                raise ScanError(f"scope path not found: {scope}")
            scan_path = candidate
        manifests = select_manifests(evaluator_ids, dimensions)
        if not manifests:
            raise ScanError("no approved evaluators matched the requested filters")
        config_doc = load_config_doc(config)
        results = run_all(
            scan_path,
            revision=revision_info["revision"],
            config=config_doc,
            manifests=manifests,
        )
        return _build_report(
            input_target, resolved, revision_info, scan_path, scope,
            config, manifests, results,
        )
    finally:
        if resolved.get("temp_root"):
            shutil.rmtree(resolved["temp_root"], ignore_errors=True)


def _build_report(input_target, resolved, revision_info, scan_path, scope,
                  config, manifests, results):
    status_counts = Counter(result.get("outcome") for result in results)
    dimension_counts = defaultdict(lambda: Counter())
    findings = []
    for result in results:
        criterion = result.get("criterion") or {}
        evaluator = result.get("evaluator") or {}
        dimension = criterion_dimension(criterion.get("ref"))
        dimension_counts[dimension][result.get("outcome")] += 1
        findings.append(
            {
                "dimension": dimension,
                "criterion": criterion.get("ref"),
                "criterion_version": criterion.get("version"),
                "criterion_content_hash": criterion.get("content_hash"),
                "evaluator": evaluator.get("ref"),
                "evaluator_version": evaluator.get("version"),
                "evaluator_content_hash": evaluator.get("content_hash"),
                "status": result.get("outcome"),
                "scope_paths": len((result.get("scope") or {}).get("paths") or []),
                "evidence": result.get("evidence") or [],
                "limitations": result.get("limitations") or [],
            }
        )
    return {
        "contract": SCAN_CONTRACT,
        "target": {
            "input": input_target or ".",
            "source": resolved["source"],
            "path": str(resolved["path"]),
            "repository": resolved.get("repository"),
            "owner": resolved.get("owner"),
            "repo": resolved.get("repo"),
            "requested_ref": resolved.get("requested_ref"),
            "url": resolved.get("url"),
            "revision": revision_info["revision"],
            "revision_type": revision_info["revision_type"],
            "dirty": revision_info["dirty"],
        },
        "scope": {
            "requested": scope,
            "path": str(scan_path),
            "subject": TargetTree(scan_path, revision=revision_info["revision"]).subject,
        },
        "config": str(config) if config else None,
        "evaluators": [
            {
                "ref": manifest["id"],
                "version": manifest.get("version"),
                "content_hash": manifest.get("content_hash"),
                "evaluator_kind": manifest.get("evaluator_kind"),
                "criterion": (manifest.get("criterion") or {}).get("ref"),
                "criterion_version": (manifest.get("criterion") or {}).get("version"),
            }
            for _path, manifest in manifests
        ],
        "summary": {
            "total": len(results),
            "status_counts": {status: status_counts.get(status, 0) for status in STATUSES},
            "dimension_counts": {
                dim: {status: dimension_counts[dim].get(status, 0) for status in STATUSES}
                for dim in sorted(dimension_counts)
            },
            "aggregate_score": None,
            "no_aggregate_score_rationale": (
                "Software Fitness reports dimension-level evidence and statuses; "
                "it does not produce an aggregate score or claim competitiveness."
            ),
        },
        "findings": findings,
        "results": results,
        "limitations": [
            "Python-only reference evaluators: non-Python targets yield unavailable/unsupported, not pass/fail.",
            "Semantic criteria use deterministic rubrics as documented approximations, not human semantic equivalence.",
            "No aggregate score is produced; non-applicability and unavailable evidence are reported explicitly.",
            "GitHub fetching uses the public GitHub API and codeload tarballs; private repositories need a token with access.",
        ],
    }


def _first_evidence(evidence, limit=3):
    lines = []
    for item in evidence[:limit]:
        location = item.get("location") or ""
        observed = (item.get("observed") or "").strip().splitlines()[0]
        lines.append(f"      - {location}: {observed}" if location else f"      - {observed}")
    if len(evidence) > limit:
        lines.append(f"      - ... ({len(evidence) - limit} more evidence items; use --format json)")
    return lines


def format_text(report):
    target = report["target"]
    summary = report["summary"]
    lines = [
        "Software Fitness scan",
        f"Target: {target['input']} [{target['source']}]"
        + (f" repository={target['repository']}" if target.get("repository") else ""),
        f"Revision: {target['revision']} ({target['revision_type']}"
        + (", dirty working tree" if target.get("dirty") else "")
        + ")",
        f"Scope: {report['scope']['subject']['target']}"
        + (f" (requested: {report['scope']['requested']})" if report["scope"].get("requested") else ""),
        f"Evaluators: {len(report['evaluators'])} approved evaluator(s)",
        "Summary: " + " ".join(f"{status}={summary['status_counts'][status]}" for status in STATUSES),
        "By dimension:",
    ]
    for dim, counts in summary["dimension_counts"].items():
        lines.append(
            f"  {dim}: "
            + " ".join(f"{status}={counts[status]}" for status in STATUSES if counts[status])
        )
    lines.append("")
    lines.append("Findings:")
    non_passed = [f for f in report["findings"] if f["status"] != "passed"]
    passed = [f for f in report["findings"] if f["status"] == "passed"]
    if not non_passed:
        lines.append("  (none — all evaluators passed)")
    for finding in non_passed:
        lines.append(
            f"  [{finding['status'].upper()}] {finding['criterion']}@{finding['criterion_version']} "
            f"via {finding['evaluator']}@{finding['evaluator_version']}"
        )
        lines.append(f"    dimension={finding['dimension']} scope_paths={finding['scope_paths']}")
        lines.extend(_first_evidence(finding["evidence"]))
        if finding["limitations"]:
            lines.append(f"    limitations: {finding['limitations'][0]}")
    if passed:
        lines.append("")
        lines.append("Passed:")
        for finding in passed:
            lines.append(
                f"  [PASSED] {finding['criterion']}@{finding['criterion_version']} "
                f"via {finding['evaluator']}@{finding['evaluator_version']}"
            )
    lines.append("")
    lines.append(
        "Note: no aggregate score; statuses are passed|failed|not-applicable|not-evaluated|unavailable."
    )
    return "\n".join(lines)


def build_parser():
    parser = argparse.ArgumentParser(
        prog="scan.py",
        description=(
            "Scan a code repository (local directory, default current directory; "
            "or GitHub repo owner/repo or URL) with approved Software Fitness "
            "criteria and evaluators."
        ),
    )
    parser.add_argument(
        "target",
        nargs="?",
        default=".",
        help="local repository path (default: current directory), GitHub owner/repo, or GitHub URL",
    )
    parser.add_argument("--ref", help="GitHub branch, tag, or commit sha (default: default branch)")
    parser.add_argument("--scope", help="optional repository-relative path to restrict the scan")
    parser.add_argument("--config", help="optional JSON exception config path")
    parser.add_argument("--evaluator", action="append", dest="evaluators",
                        help="restrict to an evaluator id (repeatable)")
    parser.add_argument("--dimension", action="append", dest="dimensions",
                        choices=DIMENSIONS, help="restrict to a dimension (repeatable)")
    parser.add_argument("--format", choices=("text", "json", "sarif"), default="text")
    parser.add_argument("--output", help="also write the report to this path")
    parser.add_argument("--token", help="GitHub API token (default: GITHUB_TOKEN or GH_TOKEN env)")
    parser.add_argument(
        "--fail-on",
        choices=("none", "failed"),
        default="none",
        help="exit 2 when any finding has status failed (default: none)",
    )
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    token = args.token or os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    try:
        report = scan_repository(
            input_target=args.target,
            ref=args.ref,
            scope=args.scope,
            config=args.config,
            evaluator_ids=args.evaluators,
            dimensions=args.dimensions,
            token=token,
        )
        if args.format == "json":
            text = json.dumps(report, indent=2, ensure_ascii=False)
        elif args.format == "sarif":
            text = json.dumps(to_sarif_many(report["results"]), indent=2, ensure_ascii=False)
        else:
            text = format_text(report)
        if args.output:
            path = Path(args.output)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text + "\n", encoding="utf-8")
        print(text)
        if args.fail_on == "failed" and report["summary"]["status_counts"]["failed"] > 0:
            return 2
        return 0
    except ScanError as exc:
        print(f"scan error: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001 - surface unexpected runtime failures cleanly
        print(f"scan failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
