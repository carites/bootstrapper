# Lens: code

- **Correctness**: it does what the spec's requirements say. Look for edge
  cases, missing awaits, unhandled errors, and off-by-one or wrong-path bugs.
- **Reach**: other code that calls, imports or reads what changed still works,
  including code that other jobs merged recently.
- **Simplicity**: it is the smallest change that fully meets the spec, with no
  speculative options, fallbacks, hidden defaults or swallowed errors.
- **Reuse**: it uses existing helpers, components and patterns instead of
  duplicating them.
- **Conventions**: the repo's style as AGENTS.md and the neighbouring code show
  it, and comment density like the neighbouring code.
- **Docs**: AGENTS.md and any docs it lists are updated where the change
  requires it.
- **Tests**: new behaviour has tests where the repo has a test runner, and no
  existing test was weakened, skipped or special-cased to pass.
- **Commits**: short one-line messages and nothing stray committed. Never ask
  for commits to be rewritten over trailers or attribution.
