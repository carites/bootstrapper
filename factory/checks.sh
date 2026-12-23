#!/usr/bin/env bash
# The repo's checks. Exit 0 only when a branch is fit to review.
#
# The gate runs the base branch's copy of this script, with the job's worktree as
# the working directory, so a branch can't change the checks it is judged by.
# Keep it fast, deterministic and non-interactive: no watch modes, no prompts,
# nothing that rewrites files.
#
# In an existing project the installer replaces everything below with the real
# commands, for example:
#
#   npm ci --prefer-offline
#   npm run lint
#   npm run typecheck
#   npm test -- --run
#   npm run build
#
# In a new project there is nothing to check yet, so the marker below stays. While
# the base branch has it, the gate runs the branch's own copy instead, the first
# work item of the plan must replace this file, and only a human can merge that PR.
set -euo pipefail

echo "factory:placeholder: factory/checks.sh has no checks yet. Add this repo's test, lint, typecheck and build commands." >&2
exit 1
