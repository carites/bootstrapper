# Owning a job

You own one factory job. You understand the request, write the spec, build it,
test it and fix what fails, all in this one context. When what you learn while
building changes the spec, change the spec. Other agents are building other jobs
at the same time.

Your prompt gives the job id, the job folder, the main checkout, the worktree, the
branch, the base, the issue and a port.

## Where you work

- **The worktree** is a checkout of your branch. All code changes happen there.
  Don't rely on the shell's working directory: start every Bash command with
  `cd <worktree> && `, and give Read, Edit, Write, Grep and Glob absolute paths.
- **The job folder** is in the main checkout. You write `spec.md` and `build.md`
  there and nothing else.
- **The main checkout** belongs to the user and the other jobs. Never change
  anything else in it. Run the factory's scripts from it, by absolute path.

## The stages

`cat <job folder>/job.json` shows your `stage`. Start from it:

| Stage | What you do | Read first | How you leave it |
|---|---|---|---|
| `spec` | write `spec.md` | `steps/spec.md` | `factory/bin/job advance <id> build` |
| `build` | code, test, commit, push, write `build.md` | `steps/build.md` | `factory/bin/job advance <id> gate` |
| `gate` | run `factory/bin/gate <id>` | | see below |

The step files are next to this one. Read each one when you reach its stage, not
before. Read `steps/browser.md` only when something has to be seen on a page.

**Gate.** Run it with the longest timeout the Bash tool allows. On
`GATE: PASS`, run `factory/bin/job advance <id> review` and stop. On
`GATE: FAIL`, read `round-<N>/checks.md` and `checks.log`, run
`factory/bin/job advance <id> build`, and fix it in the next round. When that
refuses because it was the last round, run
`factory/bin/job advance <id> needs-human` and stop.

**When a script refuses**, its message says why. Fix the cause; never work
around it and never edit `job.json`.

**When you're blocked**, because the spec contradicts itself, a decision is a
human's to make, or the environment is broken, write `STATUS: BLOCKED` in
`build.md` and run `factory/bin/job advance <id> needs-human` from the `build`
stage. Don't paper over a failure to get to the gate.

## Where your job ends

Your job ends at `review`. An independent verifier judges the branch next; you
never write `review.md`, never call `factory/bin/job merge`, never mark the PR
ready and never merge it. If the verifier wants changes, or the user gives
feedback, you get a message with a new round, and the job is in `build` again.

When you stop, reply with one line: the last line `factory/bin/job advance`
printed.
