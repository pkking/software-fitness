"""Unsupported/context-required routing evaluator for
criterion.code-quality.boy-scout.improvement.

The approved criterion declares operationalization.hint = "context-required"
and reliably_operationalizable = false. The Boy Scout Rule is comparative: it
requires a base revision, the touched change set, and reviewer context to judge
whether a change left code cleaner. This evaluator therefore only locates
in-scope files as candidates for comparison and NEVER assigns passed or failed.
With in-scope Python files present the outcome is not-evaluated (unsupported
routing); with no source files the outcome is not-applicable; non-Python
targets are unavailable/unsupported.
"""

from ..contract import evidence_item
from .base import Evaluator
from .common import reproduce_command


class BoyScoutImprovementEvaluator(Evaluator):
    id = "evaluator.code-quality.boy-scout.improvement.unsupported"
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

        evidence = []
        readable = 0
        unreadable = 0
        for rel_path, path in target.python_files:
            try:
                path.read_text(encoding="utf-8")
                readable += 1
                evidence.append(
                    evidence_item(
                        "source-location",
                        rel_path,
                        "in-scope file candidate for boy-scout improvement review; "
                        "whether the touched code became cleaner requires a base "
                        "revision and reviewer context",
                        reproduce,
                    )
                )
            except (OSError, UnicodeDecodeError) as exc:
                unreadable += 1
                evidence.append(
                    evidence_item(
                        "source-location",
                        rel_path,
                        f"Could not read in-scope file: {exc}",
                        reproduce,
                    )
                )

        evidence.append(
            evidence_item(
                "judgment",
                "aggregate",
                f"Located {len(target.python_files)} in-scope Python file(s) as "
                "boy-scout candidates. Criterion is context-required and not "
                "reliably operationalizable; no automatic pass/fail disposition "
                "is produced.",
                reproduce,
            )
        )
        scope = target.scope(
            description=(
                "In-scope hand-written Python files at the pinned revision; files "
                "are only located as candidates and never auto-judged for improvement."
            ),
            paths=[rel for rel, _ in target.python_files],
        )

        if readable == 0:
            result = self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="unavailable",
                evidence=evidence,
                limitations=limitations,
                scope=scope,
                notes=[
                    f"{unreadable} in-scope file(s) could not be read; no verdict is produced.",
                    "unsupported routing: criterion.boy-scout.improvement is never auto-passed or auto-failed.",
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
                    "evaluator locates candidate files and routes improvement judgment to human review.",
                    "unsupported routing: criterion.boy-scout.improvement is never auto-passed or auto-failed.",
                ],
                unsupported=True,
                ambiguous=True,
            )
        if result["outcome"] in ("passed", "failed"):
            raise RuntimeError("boy-scout evaluator must never auto-pass or auto-fail")
        return result
