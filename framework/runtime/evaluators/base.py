"""Base evaluator contract.

An evaluator receives:
  - criterion: the approved criterion artifact dict
  - manifest: its own evaluator-manifest dict
  - target: a TargetTree pinned to a revision
  - config: optional dict from --config (e.g. approved exception records)

and returns a result dict conforming to framework/runtime/contract.py.
"""

from ..contract import evidence_item, make_result


class Evaluator:
    id = None
    kind = None

    def evaluate(self, criterion, manifest, target, config=None):
        raise NotImplementedError

    def _result(
        self,
        *,
        criterion,
        manifest,
        target,
        definition,
        evidence,
        limitations,
        scope=None,
        notes=None,
        unsupported=False,
        ambiguous=False,
    ):
        return make_result(
            subject=target.subject,
            criterion=criterion,
            manifest=manifest,
            definition=definition,
            evidence=evidence,
            limitations=limitations,
            scope=scope or target.scope(),
            notes=notes,
            unsupported=unsupported,
            ambiguous=ambiguous,
        )

    def _limitations(self, criterion, manifest):
        merged = []
        merged.extend(manifest.get("outputs", {}).get("limitations", {}).get("known_limitations", []))
        for item in criterion.get("limitations", []):
            if item not in merged:
                merged.append(item)
        return merged

    def _no_python_source_result(self, *, criterion, manifest, target):
        if target.has_any_source():
            evidence = [
                evidence_item(
                    "source-location",
                    "target",
                    "No in-scope Python source files found; reference evaluators "
                    "support Python only in P0, so the target language is not evaluated.",
                    "python3 framework/tools/fitness.py run "
                    f"--evaluator {manifest['id']} --target {target.target}",
                )
            ]
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="unavailable",
                evidence=evidence,
                limitations=self._limitations(criterion, manifest)
                + ["Reference evaluator supports Python source files only."],
                scope=target.scope(
                    description="No in-scope Python source files; other source languages present.",
                    paths=[],
                    excluded=[rel for rel, _ in target.other_source_files][:50],
                ),
                notes=["unsupported source language for the P0 Python reference implementation"],
                unsupported=True,
            )
        evidence = [
            evidence_item(
                "source-location",
                "target",
                "No in-scope source files found at the pinned revision.",
                "python3 framework/tools/fitness.py run "
                f"--evaluator {manifest['id']} --target {target.target}",
            )
        ]
        return self._result(
            criterion=criterion,
            manifest=manifest,
            target=target,
            definition="non_applicability",
            evidence=evidence,
            limitations=self._limitations(criterion, manifest),
            scope=target.scope(
                description="No in-scope source files at the pinned revision.",
                paths=[],
                excluded=["documentation-only or configuration-only target"],
            ),
        )
