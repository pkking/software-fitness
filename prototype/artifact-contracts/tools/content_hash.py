#!/usr/bin/env python3
"""PROTOTYPE tool — canonical content hash + hash-chain check for artifact examples.

Stdlib only. Not production; throwaway demo for ticket #18.

Canonical form: UTF-8 JSON, sorted keys, no whitespace, excluding the
top-level keys "content_hash", "signature", and "approval".

Commands:
  stamp   compute and write content_hash into every example (dependency order),
          and fill in cross-artifact reference hashes by matching ref -> id
  check   recompute hashes and verify every reference matches its target
"""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"

ORDER = [
    "criterion.example.json",
    "evaluator-manifest.example.json",
    "evaluation-run.example.json",
    "baseline-manifest.example.json",
    "approval-record.example.json",
]

EXCLUDED = {"content_hash", "signature", "approval"}


def canonical_bytes(obj):
    stripped = {k: v for k, v in obj.items() if k not in EXCLUDED}
    return json.dumps(stripped, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def content_hash(obj):
    return "sha256:" + hashlib.sha256(canonical_bytes(obj)).hexdigest()


def load_all():
    docs = {}
    for name in ORDER:
        path = EXAMPLES / name
        if path.exists():
            docs[name] = json.loads(path.read_text(encoding="utf-8"))
    return docs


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
    # pass 1: own hashes (references filled with a stable placeholder first)
    for name in ORDER:
        if name not in docs:
            continue
        refs = []
        walk_refs(docs[name], refs)
        for r in refs:
            r["content_hash"] = "sha256:" + "0" * 64
        docs[name]["content_hash"] = content_hash(docs[name])
    by_id = {d["id"]: d for d in docs.values()}
    # pass 2: resolve reference hashes, then recompute own hashes until stable
    for _ in range(len(ORDER) + 1):
        changed = False
        for name in ORDER:
            if name not in docs:
                continue
            doc = docs[name]
            refs = []
            walk_refs(doc, refs)
            for r in refs:
                target = by_id.get(r["ref"])
                if target and r["content_hash"] != target["content_hash"]:
                    r["content_hash"] = target["content_hash"]
                    changed = True
            new_hash = content_hash(doc)
            if doc["content_hash"] != new_hash:
                doc["content_hash"] = new_hash
                changed = True
        if not changed:
            break
    for name in ORDER:
        if name in docs:
            (EXAMPLES / name).write_text(
                json.dumps(docs[name], indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )
    print("stamped:", ", ".join(n for n in ORDER if n in docs))


def check():
    docs = load_all()
    by_id = {d["id"]: d for d in docs.values()}
    ok = True
    for name, doc in docs.items():
        expected = content_hash(doc)
        actual = doc.get("content_hash")
        status = "OK " if expected == actual else "BAD"
        if expected != actual:
            ok = False
        print(f"[{status}] {name}: own hash {actual}")
        refs = []
        walk_refs(doc, refs)
        for r in refs:
            target = by_id.get(r["ref"])
            if target is None:
                print(f"        [SKIP] {r['ref']} (not in examples/)")
                continue
            match = target["content_hash"] == r["content_hash"] and target["version"] == r["version"]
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
