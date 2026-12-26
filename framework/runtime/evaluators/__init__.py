"""Candidate evaluator registry (P0 reference implementations)."""

from .context_sensitive import CommentsContextSensitiveEvaluator
from .do_one_thing import DoOneThingEvaluator
from .duplication import DuplicationAvoidRepetitionEvaluator
from .evolvability import (
    BehaviorPreservingChangeEvaluator,
    ChangePropagationCouplingEvaluator,
    DomainBoundaryIsolationEvaluator,
)
from .explain_in_code import IntentExplainInCodeEvaluator
from .naming import NamingIntentionRevealingEvaluator
from .overfitted_candidate import OverfittedSmallFunctionsEvaluator
from .performance import (
    PerformanceBottleneckEvaluator,
    PerformanceReproducibleBaselineEvaluator,
    PerformanceUnitResourceCostEvaluator,
)
from .small_functions import SmallFunctionsEvaluator
from .usability import (
    CognitiveLoadConciseOutputEvaluator,
    DiscoverabilitySelfExplainingCliEvaluator,
    TaskValidationUnsupportedEvaluator,
)

_EVALUATORS = [
    SmallFunctionsEvaluator(),
    NamingIntentionRevealingEvaluator(),
    DoOneThingEvaluator(),
    DuplicationAvoidRepetitionEvaluator(),
    IntentExplainInCodeEvaluator(),
    CommentsContextSensitiveEvaluator(),
    BehaviorPreservingChangeEvaluator(),
    ChangePropagationCouplingEvaluator(),
    DomainBoundaryIsolationEvaluator(),
    PerformanceReproducibleBaselineEvaluator(),
    PerformanceBottleneckEvaluator(),
    PerformanceUnitResourceCostEvaluator(),
    CognitiveLoadConciseOutputEvaluator(),
    DiscoverabilitySelfExplainingCliEvaluator(),
    TaskValidationUnsupportedEvaluator(),
]

_BY_ID = {evaluator.id: evaluator for evaluator in _EVALUATORS}
_VERSION_OVERRIDES = {
    (
        "evaluator.code-quality.complexity.small-functions.ast",
        "0.2.0",
    ): OverfittedSmallFunctionsEvaluator(),
}


def all_evaluators():
    return list(_EVALUATORS)


def get_evaluator(evaluator_id, version=None):
    if version is not None:
        override = _VERSION_OVERRIDES.get((evaluator_id, str(version)))
        if override is not None:
            return override
    return _BY_ID.get(evaluator_id)


def evaluator_ids():
    return sorted(_BY_ID)
