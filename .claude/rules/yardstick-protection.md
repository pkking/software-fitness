# Yardstick protection rule

Applies to `framework/criteria/**`, `framework/evaluators/**`, `framework/runtime/evaluators/**`, `framework/validation/**`, `framework/runs/**`, `framework/baselines/**`, `framework/verifications/**`, `framework/assessments/**`, `framework/portability/**`, `framework/approvals/**`, and `framework/tools/**`.

Before modifying any of these paths:

1. Prefer a new version file/directory; never overwrite an approved version.
2. Add independent validation evidence on unchanged public + held-out case sets and thresholds.
3. Add or update an approval record under `framework/approvals/<id>/<version>.json` pinning `(ref, version, content_hash)` with `previous_version` lineage and `not_author_of` listing new artifacts.
4. A non-author maintainer must approve; self-approval is rejected.
5. Run `python3 framework/tools/check_protection.py --base main --head HEAD` and confirm `YARDSTICK PROTECTION: OK`.

Never edit approved criteria, evaluators, thresholds, held-out cases, or governance tooling to make a candidate look better. If a finding is wrong, record a confirmed finding and use the authorized revision process (`docs/governance/README.md`).
