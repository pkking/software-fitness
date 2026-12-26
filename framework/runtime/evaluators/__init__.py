"""Candidate evaluator registry (P0 reference implementations)."""

from .context_sensitive import CommentsContextSensitiveEvaluator
from .do_one_thing import DoOneThingEvaluator
from .duplication import DuplicationAvoidRepetitionEvaluator
from .explain_in_code import IntentExplainInCodeEvaluator
from .naming import NamingIntentionRevealingEvaluator
from .small_functions import SmallFunctionsEvaluator

_EVALUATORS = [
    SmallFunctionsEvaluator(),
    NamingIntentionRevealingEvaluator(),
    DoOneThingEvaluator(),
    DuplicationAvoidRepetitionEvaluator(),
    IntentExplainInCodeEvaluator(),
    CommentsContextSensitiveEvaluator(),
]

_BY_ID = {evaluator.id: evaluator for evaluator in _EVALUATORS}


def all_evaluators():
    return list(_EVALUATORS)


def get_evaluator(evaluator_id):
    return _BY_ID.get(evaluator_id)


def evaluator_ids():
    return sorted(_BY_ID)
