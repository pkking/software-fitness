"""Deterministic reference evaluators for P1 usability criteria.

Three evaluators live here (Python 3 stdlib only, no network, deterministic):

  - evaluator.usability.cognitive-load.concise-cli-output.ast
      Locates CLI modules in the pinned Python tree and flags verbose static
      output blocks, multi-line messages, and decorative separator banners.
  - evaluator.usability.discoverability.self-explaining-cli.ast
      Checks argparse-based CLI modules for a usage description, per-argument
      help text, and the absence of silent exception handlers.
  - evaluator.usability.task-validation.representative-user-task.unsupported
      Routes task-validation claims to not-evaluated: judging whether a
      representative user-task study was run, with real or proxy participants
      and valid measurements, requires human/project context and is never
      assigned passed/failed automatically.
"""

from ..contract import evidence_item
from .base import Evaluator
from .cli_analysis import (
    add_argument_calls,
    has_decorative_separator,
    has_delegated_call,
    is_output_call,
    message_line_count,
    module_assignments,
    module_has_cli_marker,
    output_calls_with_runs,
    parse_modules,
    parser_calls,
    resolve_string,
    silent_exception_handlers,
    static_call_text,
)
from .common import location, reproduce_command


def _threshold(criterion, parameter, default=None):
    thresholds = (
        criterion.get("criterion", {}).get("heuristic", {}).get("thresholds", [])
    )
    for item in thresholds:
        if item.get("parameter") == parameter:
            return item.get("value")
    return default


def _parse_error_evidence(rel_path, error, reproduce):
    return evidence_item(
        "parse-error",
        rel_path,
        f"Python source could not be parsed: {error}",
        reproduce,
    )


class _CliEvaluatorBase(Evaluator):
    def _prepare(self, criterion, manifest, target):
        reproduce = reproduce_command(manifest, target.target)
        modules, parse_errors = parse_modules(target)
        cli_modules = [m for m in modules if module_has_cli_marker(m["tree"])]
        return reproduce, modules, parse_errors, cli_modules

    def _unparseable_only(self, *, criterion, manifest, target, parse_errors, reproduce):
        evidence = [
            _parse_error_evidence(rel, error, reproduce)
            for rel, error in parse_errors
        ]
        return self._result(
            criterion=criterion,
            manifest=manifest,
            target=target,
            definition="unavailable",
            evidence=evidence,
            limitations=self._limitations(criterion, manifest),
            notes=["all in-scope Python source files failed to parse"],
        )

    def _no_cli_result(
        self,
        *,
        criterion,
        manifest,
        target,
        parse_errors,
        reproduce,
        limitation_note,
    ):
        if parse_errors:
            evidence = [
                evidence_item(
                    "source-location",
                    "target",
                    "No CLI entry point was found in parsed modules, but "
                    f"{len(parse_errors)} in-scope Python file(s) failed to "
                    "parse; a hidden CLI surface cannot be excluded.",
                    reproduce,
                )
            ] + [
                _parse_error_evidence(rel, error, reproduce)
                for rel, error in parse_errors
            ]
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="insufficient_evidence",
                evidence=evidence,
                limitations=self._limitations(criterion, manifest) + [limitation_note],
                notes=["partial parse prevented a CLI applicability decision"],
                ambiguous=True,
            )
        evidence = [
            evidence_item(
                "source-location",
                "target",
                "No CLI entry point or CLI library usage was found in the "
                "in-scope Python modules; the criterion does not apply to this "
                "non-CLI target.",
                reproduce,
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
                description="In-scope Python modules contain no CLI entry point.",
                paths=[rel for rel, _ in target.python_files],
                excluded=["documentation-only or library-only target"],
            ),
        )


class CognitiveLoadConciseOutputEvaluator(_CliEvaluatorBase):
    id = "evaluator.usability.cognitive-load.concise-cli-output.ast"
    kind = "deterministic"

    def evaluate(self, criterion, manifest, target, config=None):
        if not target.python_files:
            return self._no_python_source_result(
                criterion=criterion, manifest=manifest, target=target
            )
        reproduce, _modules, parse_errors, cli_modules = self._prepare(
            criterion, manifest, target
        )
        limitations = self._limitations(criterion, manifest)
        if parse_errors and not _modules:
            return self._unparseable_only(
                criterion=criterion,
                manifest=manifest,
                target=target,
                parse_errors=parse_errors,
                reproduce=reproduce,
            )
        if not cli_modules:
            return self._no_cli_result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                parse_errors=parse_errors,
                reproduce=reproduce,
                limitation_note="CLI applicability cannot be decided while files fail to parse.",
            )

        max_calls = _threshold(criterion, "max_consecutive_output_calls", 3)
        max_lines = _threshold(criterion, "max_lines_per_message", 1)
        evidence = []
        violations = []
        ambiguous = []

        for module in cli_modules:
            rel_path = module["rel_path"]
            tree = module["tree"]
            calls, max_run, run_locations = output_calls_with_runs(tree)
            static_lines = []
            module_violations = []
            for call in calls:
                text = static_call_text(call)
                lines = message_line_count(text)
                if lines is not None:
                    static_lines.append(lines)
                loc = location(rel_path, call)
                if lines is not None and lines > max_lines:
                    module_violations.append(
                        (
                            loc,
                            f"static user-facing message spans {lines} lines "
                            f"(limit {max_lines}).",
                        )
                    )
                if has_decorative_separator(text):
                    module_violations.append(
                        (
                            loc,
                            "static user-facing message contains a decorative "
                            "separator/banner line.",
                        )
                    )
            if max_run > max_calls:
                for stmt, run in run_locations:
                    if run > max_calls:
                        module_violations.append(
                            (
                                location(rel_path, stmt),
                                f"{run} consecutive user-facing output calls "
                                f"(limit {max_calls}).",
                            )
                        )
            evidence.append(
                evidence_item(
                    "source-structure",
                    rel_path,
                    f"CLI module analysed: output_calls={len(calls)}, "
                    f"max_consecutive_output_calls={max_run}, "
                    f"max_static_message_lines={max(static_lines) if static_lines else 0}, "
                    f"limits=({max_calls}, {max_lines}).",
                    reproduce,
                )
            )
            for loc, observed in module_violations:
                violations.append((loc, observed))
                evidence.append(
                    evidence_item("output-block", loc, observed, reproduce)
                )
            if not calls and has_delegated_call(tree):
                ambiguous.append(
                    (
                        rel_path,
                        "CLI module emits no statically visible output and calls "
                        "a helper; user-facing output may be delegated outside "
                        "the analysed module.",
                    )
                )
                evidence.append(
                    evidence_item(
                        "output-delegation",
                        rel_path,
                        "No static output call found; output may be produced by "
                        "a helper call outside this module.",
                        reproduce,
                    )
                )

        for rel, error in parse_errors:
            evidence.append(_parse_error_evidence(rel, error, reproduce))

        if violations:
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="violation",
                evidence=evidence,
                limitations=limitations,
                notes=[
                    f"{len(violations)} concise-output violation(s) in CLI modules"
                ],
            )
        if ambiguous or parse_errors:
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="insufficient_evidence",
                evidence=evidence,
                limitations=limitations,
                notes=["output conciseness could not be determined from static evidence"],
                ambiguous=True,
            )
        return self._result(
            criterion=criterion,
            manifest=manifest,
            target=target,
            definition="compliance",
            evidence=evidence,
            limitations=limitations,
            notes=["all in-scope CLI modules keep static output within project limits"],
        )


class DiscoverabilitySelfExplainingCliEvaluator(_CliEvaluatorBase):
    id = "evaluator.usability.discoverability.self-explaining-cli.ast"
    kind = "deterministic"

    def _analyse_module(self, rel_path, tree, reproduce):
        assignments = module_assignments(tree)
        parsers = parser_calls(tree)
        arguments = add_argument_calls(tree)
        violations = []
        ambiguous = []
        evidence = []
        if not parsers:
            ambiguous.append(
                (
                    rel_path,
                    "CLI marker present but no argparse ArgumentParser call is "
                    "statically visible (for example a parser factory or "
                    "click/typer app); usage metadata cannot be inspected.",
                )
            )
            evidence.append(
                evidence_item(
                    "cli-parser",
                    rel_path,
                    "CLI module has no statically visible ArgumentParser call; "
                    "help/discoverability metadata cannot be inspected.",
                    reproduce,
                )
            )
            return evidence, violations, ambiguous

        description_present = False
        description_unresolved = False
        description_empty = False
        for parser in parsers:
            kwargs = {kw.arg: kw.value for kw in parser.keywords if kw.arg}
            desc_node = kwargs.get("description") or kwargs.get("epilog")
            if desc_node is None:
                continue
            resolved = resolve_string(desc_node, assignments)
            if resolved is None:
                description_unresolved = True
            elif resolved.strip():
                description_present = True
            else:
                description_empty = True
                violations.append(
                    (
                        location(rel_path, parser),
                        "ArgumentParser declares an empty description/epilog.",
                    )
                )
        if not description_present and not description_unresolved and not description_empty:
            violations.append(
                (
                    location(rel_path, parsers[0]),
                    "ArgumentParser has no non-empty description or epilog for "
                    "usage discovery.",
                )
            )

        help_present_count = 0
        for argument in arguments:
            kwargs = {kw.arg: kw.value for kw in argument.keywords if kw.arg}
            help_node = kwargs.get("help")
            loc = location(rel_path, argument)
            if help_node is None:
                violations.append(
                    (loc, "add_argument call has no help text explaining the option.")
                )
                continue
            resolved = resolve_string(help_node, assignments)
            if resolved is None:
                ambiguous.append(
                    (
                        loc,
                        "add_argument help text is dynamic and cannot be resolved statically.",
                    )
                )
            elif resolved.strip():
                help_present_count += 1
            else:
                violations.append(
                    (loc, "add_argument declares an empty help string.")
                )

        silent = silent_exception_handlers(tree)
        for handler in silent:
            violations.append(
                (
                    location(rel_path, handler),
                    "Exception handler neither reports nor propagates the failure; "
                    "the CLI gives no feedback when an error occurs.",
                )
            )

        evidence.append(
            evidence_item(
                "cli-metadata",
                rel_path,
                f"ArgumentParser calls={len(parsers)}, "
                f"description_present={description_present}, "
                f"add_argument calls={len(arguments)}, "
                f"arguments_with_help={help_present_count}, "
                f"silent_exception_handlers={len(silent)}.",
                reproduce,
            )
        )
        if description_unresolved:
            ambiguous.append(
                (
                    rel_path,
                    "ArgumentParser description/epilog is dynamic and cannot be resolved statically.",
                )
            )
        for loc, observed in violations:
            evidence.append(
                evidence_item("cli-help-feedback", loc, observed, reproduce)
            )
        for loc, observed in ambiguous:
            evidence.append(
                evidence_item("cli-metadata-unresolved", loc, observed, reproduce)
            )
        return evidence, violations, ambiguous

    def evaluate(self, criterion, manifest, target, config=None):
        if not target.python_files:
            return self._no_python_source_result(
                criterion=criterion, manifest=manifest, target=target
            )
        reproduce, _modules, parse_errors, cli_modules = self._prepare(
            criterion, manifest, target
        )
        limitations = self._limitations(criterion, manifest)
        if parse_errors and not _modules:
            return self._unparseable_only(
                criterion=criterion,
                manifest=manifest,
                target=target,
                parse_errors=parse_errors,
                reproduce=reproduce,
            )
        if not cli_modules:
            return self._no_cli_result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                parse_errors=parse_errors,
                reproduce=reproduce,
                limitation_note="CLI applicability cannot be decided while files fail to parse.",
            )

        evidence = []
        violations = []
        ambiguous = []
        for module in cli_modules:
            module_evidence, module_violations, module_ambiguous = self._analyse_module(
                module["rel_path"], module["tree"], reproduce
            )
            evidence.extend(module_evidence)
            violations.extend(module_violations)
            ambiguous.extend(module_ambiguous)
        for rel, error in parse_errors:
            evidence.append(_parse_error_evidence(rel, error, reproduce))

        if violations:
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="violation",
                evidence=evidence,
                limitations=limitations,
                notes=[
                    f"{len(violations)} discoverability/feedback violation(s) in CLI modules"
                ],
            )
        if ambiguous or parse_errors:
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="insufficient_evidence",
                evidence=evidence,
                limitations=limitations,
                notes=["CLI help/feedback metadata could not be fully resolved"],
                ambiguous=True,
            )
        return self._result(
            criterion=criterion,
            manifest=manifest,
            target=target,
            definition="compliance",
            evidence=evidence,
            limitations=limitations,
            notes=["all in-scope argparse CLI modules declare usage help and feedback"],
        )


class TaskValidationUnsupportedEvaluator(_CliEvaluatorBase):
    id = "evaluator.usability.task-validation.representative-user-task.unsupported"
    kind = "deterministic"

    def evaluate(self, criterion, manifest, target, config=None):
        if not target.python_files:
            return self._no_python_source_result(
                criterion=criterion, manifest=manifest, target=target
            )
        reproduce, _modules, parse_errors, cli_modules = self._prepare(
            criterion, manifest, target
        )
        limitations = self._limitations(criterion, manifest)
        required_context = criterion.get("operationalization", {}).get(
            "required_context", []
        )
        for item in required_context:
            text = f"requires context: {item}"
            if text not in limitations:
                limitations.append(text)
        if parse_errors and not _modules:
            return self._unparseable_only(
                criterion=criterion,
                manifest=manifest,
                target=target,
                parse_errors=parse_errors,
                reproduce=reproduce,
            )
        if not cli_modules:
            if parse_errors:
                evidence = [
                    evidence_item(
                        "source-location",
                        "target",
                        "No CLI entry point found in parsed modules; parse "
                        "failures prevent deciding whether task validation applies.",
                        reproduce,
                    )
                ] + [
                    _parse_error_evidence(rel, error, reproduce)
                    for rel, error in parse_errors
                ]
                return self._result(
                    criterion=criterion,
                    manifest=manifest,
                    target=target,
                    definition="unsupported",
                    evidence=evidence,
                    limitations=limitations,
                    notes=["task validation requires project/human context"],
                    unsupported=True,
                    ambiguous=True,
                )
            evidence = [
                evidence_item(
                    "source-location",
                    "target",
                    "No CLI entry point found in in-scope Python modules; the "
                    "user-task validation criterion does not apply.",
                    reproduce,
                )
            ]
            return self._result(
                criterion=criterion,
                manifest=manifest,
                target=target,
                definition="non_applicability",
                evidence=evidence,
                limitations=limitations,
                scope=target.scope(
                    description="In-scope Python modules contain no CLI entry point.",
                    paths=[rel for rel, _ in target.python_files],
                    excluded=["library-only or documentation-only target"],
                ),
            )

        evidence = []
        for module in cli_modules:
            rel_path = module["rel_path"]
            scenario_like = []
            for node in ast_walk_functions(module["tree"]):
                lowered = node.name.lower()
                if any(token in lowered for token in ("scenario", "task", "walkthrough")):
                    scenario_like.append(node.name)
            evidence.append(
                evidence_item(
                    "context-required",
                    rel_path,
                    "CLI entry point located. Representative user-task validation "
                    "requires recorded intended users, task scenarios, success "
                    "criteria, completion time/steps, errors, effort, and "
                    "human-vs-proxy provenance; the evaluator never assigns "
                    "passed or failed automatically."
                    + (
                        f" Scenario-like functions present: {sorted(scenario_like)}."
                        if scenario_like
                        else " No scenario-like function names found; presence of "
                        "external study records cannot be inferred from code alone."
                    ),
                    reproduce,
                )
            )
        for rel, error in parse_errors:
            evidence.append(_parse_error_evidence(rel, error, reproduce))
        return self._result(
            criterion=criterion,
            manifest=manifest,
            target=target,
            definition="unsupported",
            evidence=evidence,
            limitations=limitations,
            notes=[
                "task-validation evidence requires human/project context; no pass/fail verdict is assigned"
            ],
            unsupported=True,
        )


def ast_walk_functions(tree):
    import ast

    funcs = [
        node
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    funcs.sort(key=lambda n: (getattr(n, "lineno", 0), n.name))
    return funcs
