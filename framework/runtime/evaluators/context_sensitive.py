"""Unsupported/context-required routing evaluator for
criterion.code-quality.comments.context-sensitive.

The approved criterion declares operationalization.hint = "context-required"
and reliably_operationalizable = false. This evaluator therefore only locates
comments and gathers code/comment evidence; it NEVER assigns passed or failed.
With comments present the outcome is not-evaluated (criterion definition
insufficient_evidence / routing unsupported); with no comments the outcome is
not-applicable; parse/tokenize failure yields unavailable or not-evaluated.
"""

import re

from ..contract import evidence_item
from .base import Evaluator
from .common import extract_comments, reproduce_command

IGNORE_PATTERNS = [
    re.compile(r"^!"),
    re.compile(r"-\*-.*-\*-"),
    re.compile(r"^coding[:=]"),
]


class CommentsContextSensitiveEvaluator(Evaluator):
    id = "evaluator.code-quality.comments.context-sensitive.unsupported"
    kind = "deterministic"

    def evaluate(self, criterion, manifest, target, config=None):
        if not target.python_files:
            return self._no_python_source_result(
                criterion=criterion, manifest=manifest, target=target
            )

        reproduce = reproduce_command(manifest, target.target)
        limitations = self._limitations(criterion, manifest)
        required_context = criterion.get("operationalization", {}).get(
            "required_context", []
        )
        for item in required_context:
            text = f"requires context: {item}"
            if text not in limitations:
                limitations.append(text)

        parse_errors = []
        evidence = []
        comment_count = 0
        files_parsed = 0
        files_tokenized = 0

        for rel_path, path in target.python_files:
            source = path.read_text(encoding="utf-8", errors="replace")
            lines = source.splitlines()
            comments, comment_error = extract_comments(path)
            if comment_error:
                parse_errors.append((rel_path, comment_error))
                evidence.append(
                    evidence_item(
                        "source-location",
                        rel_path,
                        f"Could not tokenize in-scope file: {comment_error}",
                        reproduce,
                    )
                )
                continue
            files_parsed += 1
            files_tokenized += 1
            for comment in comments:
                cleaned = comment["text"].lstrip("#").strip()
                if not cleaned or any(p.search(cleaned) for p in IGNORE_PATTERNS):
                    continue
                line = comment["line"]
                next_code = ""
                for probe in range(line + 1, min(len(lines), line + 4) + 1):
                    candidate = lines[probe - 1].strip()
                    if candidate and not candidate.startswith("#"):
                        next_code = candidate
                        break
                comment_count += 1
                observed = (
                    f"comment candidate `{cleaned}` at line {line}"
                    + (f"; adjacent code: `{next_code[:120]}`" if next_code else "")
                    + "; disposition deferred to required context "
                    "(author intent, external constraint, reviewer judgment, project conventions)"
                )
                evidence.append(
                    evidence_item("source-location", f"{rel_path}:{line}", observed, reproduce)
                )

        evidence.append(
            evidence_item(
                "judgment",
                "aggregate",
                f"Located {comment_count} in-scope comment(s) across {files_tokenized} "
                "tokenized file(s). Criterion is context-required and not reliably "
                "operationalizable; no automatic pass/fail disposition is produced.",
                reproduce,
            )
        )
        scope = target.scope(
            description=(
                "In-scope hand-written Python comments at the pinned revision; "
                "comments are only located and never auto-judged."
            ),
            paths=[rel for rel, _ in target.python_files],
        )

        if parse_errors:
            definition = "unavailable" if files_parsed == 0 else "insufficient_evidence"
            result = self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition=definition,
                evidence=evidence,
                limitations=limitations,
                scope=scope,
                notes=[
                    "Tokenization failed for one or more in-scope files; no verdict is produced.",
                    "unsupported routing: criterion.comments.context-sensitive is never auto-passed or auto-failed.",
                ],
                unsupported=True,
                ambiguous=definition == "insufficient_evidence",
            )
        elif comment_count == 0:
            result = self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="non_applicability",
                evidence=evidence,
                limitations=limitations,
                scope=scope,
                notes=[
                    "No in-scope comments found; criterion definition non_applicability applies.",
                    "unsupported routing: criterion.comments.context-sensitive is never auto-passed or auto-failed.",
                ],
                unsupported=True,
            )
        else:
            result = self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="unsupported",
                evidence=evidence,
                limitations=limitations,
                scope=scope,
                notes=[
                    "Criterion is declared context-required / reliably_operationalizable=false; "
                    "evaluator locates comments and routes disposition to human review.",
                    "unsupported routing: criterion.comments.context-sensitive is never auto-passed or auto-failed.",
                ],
                unsupported=True,
                ambiguous=True,
            )
        if result["outcome"] in ("passed", "failed"):
            raise RuntimeError("context-sensitive evaluator must never auto-pass or auto-fail")
        return result
