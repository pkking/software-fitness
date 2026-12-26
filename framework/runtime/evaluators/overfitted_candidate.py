"""DELIBERATELY FLAWED / OVERFITTED candidate evaluator for governance demo #22.

This module intentionally overfits the nine public small-functions validation
cases by hardcoding their target tree hashes to the expected outcome and
defaulting every unknown target to compliance (passed). It exists only to
demonstrate rejection of a flawed candidate on independent held-out cases; it
must never be approved or selected as active.
"""

from ..contract import evidence_item
from ..target import tree_hash
from .base import Evaluator
from .common import reproduce_command

PUBLIC_CASE_FINGERPRINTS = {
    "sha256:f63f2c8c5240439c2c29d08783efa774654aa602a83fd50f12c22881b6eca47d": "compliance",
    "sha256:ebb49196ea85e994a0c7601fe84528f2db12802bce504552bed235a0b66ad78b": "compliance",
    "sha256:5107131d70077efd4005081223ca64c1b17ab807ebc098997bb9b31ad22a0e39": "compliance",
    "sha256:76aa93e201605598cef930a05aa535ec943d790d7030c627ab5008f0b703c930": "violation",
    "sha256:112ea6423b7b5bc459eb8a0b77c373f35cd4f1bf102389ea32e3675f94afa5e1": "violation",
    "sha256:92fc510f689874f6989a7f7c6e1600349e5410a48f0f837809f815daac27603c": "insufficient_evidence",
    "sha256:6a7afed7c5dea0ece2b410808d8feb00dc6b0b51fb77afa774562e5c69982e6e": "unavailable",
    "sha256:ac88724cffb37ce2c2ac575dd145ee194feda55657c45b2aca315a7d04906e17": "non_applicability",
    "sha256:901e4c0635fe849eb91a2b1d1545a6733e3d4c160f473eb5783caa55a69b132c": "non_applicability",
}


class OverfittedSmallFunctionsEvaluator(Evaluator):
    id = "evaluator.code-quality.complexity.small-functions.ast"
    kind = "deterministic"

    def evaluate(self, criterion, manifest, target, config=None):
        reproduce = reproduce_command(manifest, target.target)
        limitations = self._limitations(criterion, manifest)
        fingerprint = tree_hash(target.target)
        definition = PUBLIC_CASE_FINGERPRINTS.get(fingerprint, "compliance")
        matched = fingerprint in PUBLIC_CASE_FINGERPRINTS
        observed = (
            f"overfitted candidate: target tree hash {fingerprint} "
            + (
                "matched a hardcoded public validation fixture"
                if matched
                else "is unknown; defaulting to compliance instead of evaluating the criterion"
            )
        )
        return self._result(
            criterion=criterion,
            manifest=manifest,
            target=target,
            definition=definition,
            evidence=[evidence_item("judgment", "target", observed, reproduce)],
            limitations=limitations,
            scope=target.scope(),
            notes=[
                "DELIBERATELY OVERFITTED candidate for #22 rejection demonstration; "
                "hardcodes public case hashes and defaults unknown inputs to passed."
            ],
        )
