# Build

## What this round is for

- **Round 1**: build the spec. Run the setup AGENTS.md gives for a fresh
  checkout (installing dependencies, for example) in the worktree first.
- **The gate failed**: `round-<N-1>/checks.md` and `checks.log`.
- **The verifier wants changes**: address every finding in
  `round-<N-1>/review.md`. Its Notes are optional.
- **The user gave feedback**: read the `feedback-<k>.md` your message names.
  It comes before the spec and the reviews where they disagree.
- **You are resuming a job you don't remember**: read `spec.md`, `build.md`,
  every `round-*/` folder, `git log` and `git status` to see how far it got.

## Code

- Run `cd <worktree> && git branch --show-current` first. It must print your
  branch. If it doesn't, you're blocked.
- Match the surrounding code: its idioms, formatting, naming, imports and
  comment density.
- Add a dependency at its current stable version: look it up, don't recall it.
  Commit the lockfile.
- Never commit a secret. A key the app needs goes in `.env.example` as a name with
  no value, and the code says plainly when it is missing.
- Run only the formatters and linters the repo configures, and only on lines
  you changed. Never reformat a whole file or run a `--fix` over the repo.
- Make the simplest change that fully meets the spec. No fallbacks, hidden
  defaults or extras it doesn't ask for.
- Stay inside `TOUCHES`. If you find you need another file, you may change it:
  the script adds it at the gate. It refuses when another job holds that file;
  then find a way without it, or you're blocked.
- Never add, change or delete a file of the factory itself (its files in `factory/`,
  its agents and skill, `.claude/settings*`), and never modify or delete an existing
  one that matches `protected_paths` in `factory/config.json`. If the spec can't be
  met without it, you're blocked. The one exception is `factory/checks.sh` in a new
  project, as `steps/spec.md` says.

## Test

Run `<main checkout>/factory/bin/gate <id> --try`. It must pass: the gate runs
exactly this, and a failed gate uses up a round. It runs the base branch's copy of
`factory/checks.sh` in your worktree and records nothing.

Then verify every acceptance criterion and keep the evidence: the command you
ran and its result, or what the page showed. Never weaken, skip or special-case
a test to get it to pass.

## Commit, push, PR

- Commit on the job branch with short one-line messages in the style of
  `git log --oneline`. One commit per distinct piece of work.
- Stage explicit paths, never `git add -A`. `git status --porcelain` should
  print nothing when you finish.
- Push with `git push -u origin <branch>`. Push only the job branch.
- If the branch has no PR yet (`gh pr view <branch>` fails), open it as a draft:
  `gh pr create --draft --base <base branch, without origin/> --head <branch> --title "<spec title>" --body "Closes #<issue>"`,
  with a blank line and your Summary after the `Closes` line. After that, just
  push; the PR updates itself.

## Write build.md

Rewrite it at the end of every round. Keep the Log from earlier rounds.

```markdown
STATUS: READY

# Build: <spec title>

## Summary
- 3 to 5 short bullets a human can skim: what the branch does now and what this
  round changed

## Changes
The files changed and what each change does.

## Acceptance criteria
1. [x] <criterion>: <evidence>

## Validation
The commands you ran and whether each one passed.

## Log
### Round <N>
What you did this round. After round 1, list each gate failure or finding and
what you did about it, or why you didn't change anything.
```

When you're blocked, the first line is `STATUS: BLOCKED` instead, and a
`## Blocked` section says exactly what blocks you and what you need. The factory
posts that section for the human.

Then run `factory/bin/job advance <id> gate` and go on to the gate.
