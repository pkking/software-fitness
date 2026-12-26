"""Reference evaluator runtime (Python 3 standard library only).

The runtime is a reference implementation of the artifact contracts under
``framework/``. Its JSON contracts are language- and runtime-neutral: an
evaluator consumes a criterion artifact, its own manifest, and a pinned target
source tree, and returns a JSON result carrying outcome, evidence, and
limitations. Python is only the reference implementation.
"""
