# Design

What this factory adds to the
[main-loop edition](https://github.com/carites/software-factory-claude-code-MAL)
it is built on, and why. The engine underneath is that edition's: one context per
job, an independent verifier, deterministic scripts, path-based planning of what
runs in parallel. Its `DESIGN.md` explains those.

## The idea

The older factory starts from an issue that is ready to build, in a project that
exists. This one starts earlier, from an idea and possibly an empty folder. Two
things follow: a front half that turns an idea into approved work items, and a
team of roles instead of one generic builder.

## Stages

An issue is an **idea** or a **job**.

```
idea ─→ idea-ready ─→ planning ─→ team ─→ plan-ready ─→ building ─→ accepting ─→ done
        you: plan                         you: build         │ one job per work item
                                                             ▼
intake ─→ planned ─→ spec ─→ build ─→ gate ─→ review ─→ merging ─→ merged
you: factory                   ↑_______FAIL____│__CHANGES     needs-human ─feedback→ build
```

A plain feature that turns out too big at triage becomes an idea at `planning`.
The legal moves are in `TRANSITIONS`, in `factory/lib/ideas.py` and `jobs.py`.

## Decisions

**Labels are orders, not states.** You add `idea`, `plan` or `build`; the factory
takes it off when it has done it. So the same label works twice, for a revision,
and an issue's labels never contradict where it really is. The state itself is in
`factory/jobs/`.

**You edit on GitHub, in place.** The structured idea *is* the issue's body, and
the plan is one comment. Scripts read both back before the next stage, so what
you see when you add the label is what the next agent gets. If an edit breaks the
shape of the plan, the build is refused before any issue is made. If you edit while
the agents work, the script refuses to post over it and hands them your change as a
diff to work in.

**The plan has one section per role.** The architect, engineer and designer review
at the same time, and each edits only its own file, so none overwrites another.
What they want changed elsewhere goes in a note. The product manager comes last,
settles those notes, and fits the work items to the result: someone has to read
the whole plan once after everyone has changed it.

**The team that reviewed the plan builds it, one owner per item.** The obvious way
is to pass each item along: architect, then engineer, then designer. Every handoff
loses detail and reads the same code again, which is what the main-loop edition was
written to avoid. So the roles split the *items*, not the steps: the architect
builds the foundation, the designer the tokens and components, the engineer the
features, the product manager the docs. Inside an item one agent specs, builds and
fixes in one context.

**The manager is your session, not another agent.** Parallel planning needs every
job in one context, and you need someone to talk to.

**The approved plan skips triage.** The team already chose each item's owner, files
and dependencies, so items start as planned jobs. Only single `factory` issues are
triaged.

**A new project has no checks, and that is the dangerous moment.** The gate takes
`checks.sh` from the commit a branch started from, so no branch can change the
checks it is judged by. In an empty project there is nothing to take. While the
base branch has the placeholder, the gate runs the branch's own copy, the script
insists that item 1 replaces it and that everything else comes after, and
`job merge` hands that PR to a person whatever the verifier says.

**A job can't change the factory.** An approved PR merges without you, so a branch
that rewrote the gate or the verifier's instructions would loosen the rules for every
job after it. The gate fails any branch that touches the factory's own files or Claude
Code's settings. The verifier is told to escalate such a change too, but that is a
judgement and this is a rule.

**Agents read `.worktrees/_base`, not your checkout.** The factory merges on
GitHub, so your checkout falls behind while it runs, and in a new project it would
still look empty when the third feature is planned.

**Watching costs nothing.** `job wait` polls from a script and exits when there is
something new, which wakes the session. It compares with what the manager last saw,
so it doesn't wake for the same thing twice, and it stops when its session does.

**The first steps can run on GitHub, the build can't.** Structuring and planning read the
project and end as text on an issue. What the next step needs is all there: the idea in
the issue's body, with the user's first words at the bottom, and the plan in one
comment. So `build` starts from the issue alone, whoever planned it. Building is
different: it compares every running job, keeps an owner's memory between rounds, opens
the app in a browser and merges.

On GitHub no model takes the manager's place. The order of these steps is fixed, so a
script starts each agent with `claude -p` and calls the same functions as `job advance`.
The agents get neither a shell nor GitHub's token, because they read text from an issue
while the run holds two secrets. The plan comment counts only when the factory or the
person running it wrote it, since anyone can comment on a public repository. And a plan
is marked when its idea is rewritten later, so that it can't be approved by mistake.

**Someone looks at the whole.** Each PR is verified alone. When all are in, the
product manager uses the result against the idea's own success criteria. It
reports gaps and doesn't act on them: opening more work is your decision.

## Trade-offs

- **It builds only while Claude Code is open.** That keeps the build on your plan and
  its credentials out of the repo. By default this goes for the first steps too:
  running them on GitHub means keeping a Claude token there.
- **Four reviews of a plan cost more than one.** They run once, before any code,
  where a mistake is cheapest. The designer still gets a turn on a project without
  an interface; it can say so in one line.
- **The local state is not on GitHub.** Another machine can take over an idea up to its plan, not a running
  factory. The issues, the plan and the PRs survive; `factory/jobs/` doesn't.
- **The dependency the plan missed.** Two items that don't share files can still
  break each other. The checks run after syncing catch it if a test covers it.
