#!/usr/bin/env python3
"""Canonical content hash + hash-chain check for framework artifacts.

Stdlib only.

Canonical form: UTF-8 JSON, sorted keys, no whitespace, excluding the
top-level keys "content_hash", "signature", and "approval".

Commands:
  stamp   compute and write content_hash into every artifact (dependency order),
          and resolve cross-artifact references by matching ref -> id
  check   recompute hashes and verify every reference matches its target

Artifacts live under framework/{criteria,evaluators,runs,baselines,verifications,approvals,validation,portability}/.
Schemas are not hashed artifacts.
"""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ARTIFACT_DIRS = [
    "criteria",
    "evaluators",
    "runs",
    "baselines",
    "verifications",
    "approvals",
    "validation",
    "portability",
    "assessments",
]

KIND_ORDER = [
    "criterion",
    "evaluator-manifest",
    "validation-case-set",
    "validation-config",
    "validation-report",
    "evaluation-run",
    "baseline-manifest",
    "verification-report",
    "portability-report",
    "adaptation-record",
    "six-dimension-assessment",
    "approval-record",
    "protection-policy",
    "heldout-manifest",
]

EXCLUDED = {"content_hash", "signature", "approval"}


def canonical_bytes(obj):
    stripped = {k: v for k, v in obj.items() if k not in EXCLUDED}
    return json.dumps(
        stripped, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def content_hash(obj):
    return "sha256:" + hashlib.sha256(canonical_bytes(obj)).hexdigest()


def artifact_paths():
    paths = []
    for d in ARTIFACT_DIRS:
        base = ROOT / d
        if base.exists():
            for path in sorted(base.rglob("*.json")):
                # Evaluator fixture trees are target inputs, not framework artifacts.
                if "fixtures" in path.relative_to(base).parts:
                    continue
                paths.append(path)
    return paths


def load_all():
    docs = {}
    for path in artifact_paths():
        docs[path] = json.loads(path.read_text(encoding="utf-8"))
    return docs


def sort_key(path):
    try:
        kind = json.loads(path.read_text(encoding="utf-8")).get("kind")
    except Exception:
        kind = None
    rank = KIND_ORDER.index(kind) if kind in KIND_ORDER else len(KIND_ORDER)
    return (rank, str(path))


def walk_refs(node, out):
    if isinstance(node, dict):
        if "ref" in node and "content_hash" in node and "version" in node:
            out.append(node)
        for v in node.values():
            walk_refs(v, out)
    elif isinstance(node, list):
        for v in node:
            walk_refs(v, out)


def stamp():
    docs = load_all()
    paths = sorted(docs, key=sort_key)
    for path in paths:
        refs = []
        walk_refs(docs[path], refs)
        for r in refs:
            r["content_hash"] = "sha256:" + "0" * 64
        docs[path]["content_hash"] = content_hash(docs[path])
    by_id = {
        (d["id"], d.get("version")): d
        for d in docs.values()
        if "id" in d
    }
    for _ in range(len(paths) + 2):
        changed = False
        for path in paths:
            doc = docs[path]
            refs = []
            walk_refs(doc, refs)
            for r in refs:
                target = by_id.get((r["ref"], r.get("version")))
                if target and r["content_hash"] != target["content_hash"]:
                    r["content_hash"] = target["content_hash"]
                    changed = True
            new_hash = content_hash(doc)
            if doc.get("content_hash") != new_hash:
                doc["content_hash"] = new_hash
                changed = True
        if not changed:
            break
    for path in paths:
        path.write_text(
            json.dumps(docs[path], indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    print("stamped:", ", ".join(str(p.relative_to(ROOT)) for p in paths))


def check():
    docs = load_all()
    by_id = {
        (d["id"], d.get("version")): d
        for d in docs.values()
        if "id" in d
    }
    ok = True
    for path in sorted(docs, key=sort_key):
        doc = docs[path]
        rel = path.relative_to(ROOT)
        expected = content_hash(doc)
        actual = doc.get("content_hash")
        status = "OK " if expected == actual else "BAD"
        if expected != actual:
            ok = False
        print(f"[{status}] {rel}: own hash {actual}")
        refs = []
        walk_refs(doc, refs)
        for r in refs:
            target = by_id.get((r["ref"], r.get("version")))
            if target is None:
                ok = False
                print(f"        [BAD] ref {r['ref']}@{r.get('version')} (no matching artifact)")
                continue
            match = (
                target["content_hash"] == r["content_hash"]
                and target.get("version") == r["version"]
            )
            if not match:
                ok = False
            print(
                f"        [{'OK ' if match else 'BAD'}] ref {r['ref']}@{r['version']} -> {r['content_hash'][:23]}..."
            )
    print("chain:", "consistent" if ok else "BROKEN")
    return 0 if ok else 1


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "check"
    if cmd == "stamp":
        stamp()
    elif cmd == "check":
        sys.exit(check())
    else:
        print(__doc__)
        sys.exit(2)
