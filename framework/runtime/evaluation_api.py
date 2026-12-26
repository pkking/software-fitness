"""Stable evaluation-runtime API boundary for high-level consumers.

Higher-level runtime consumers (baseline assessment, portability, and
candidate verification) depend on this adapter module instead of importing
the internal manifest-loading, evaluator-execution, and target-discovery
modules directly.

Why this boundary exists:

- ``framework/runtime/manifests.py``, ``framework/runtime/runner.py``, and
  ``framework/runtime/target.py`` are internal evaluation-runtime modules.
  Before this boundary existed, ``manifests`` had six direct dependents and
  ``runner`` had five, exceeding the approved direct-dependent limit of four
  in ``criterion.evolvability.change-propagation.coupling``.
- Consumers now depend on one declared adapter. Internal runtime API changes
  can be adapted here while the consumer-facing contract stays stable, so a
  future change to manifest loading or evaluator execution does not
  propagate into every consumer.

This module only re-exports existing implementations: it adds no runtime
behavior, performs no dynamic imports, and keeps the static dependency graph
analyzable by the approved evolvability evaluators.
"""

from .manifests import (
    FRAMEWORK_ROOT,
    ManifestError,
    active_evaluator_manifests,
    compute_content_hash,
    list_evaluator_manifests,
    load_criterion,
    load_evaluator_manifest,
    verify_manifest,
)
from .runner import _run_manifest, run_all
from .target import TargetTree, resolve_revision

__all__ = [
    "FRAMEWORK_ROOT",
    "ManifestError",
    "TargetTree",
    "_run_manifest",
    "active_evaluator_manifests",
    "compute_content_hash",
    "list_evaluator_manifests",
    "load_criterion",
    "load_evaluator_manifest",
    "resolve_revision",
    "run_all",
    "verify_manifest",
]
