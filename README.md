# Bootstrapper: a software factory that starts from an idea

Write an idea in a GitHub issue and label it. A team of Claude Code agents
structures it, plans it, reviews the plan, builds it as pull requests, and checks
the result against the idea. After that it keeps working on the project: label an
issue and it gets built.

You steer with labels, and nothing is built before you approve the plan.

| You add | To | What happens | Then you |
|---|---|---|---|
| `idea` | a rough idea | the **creator** turns it into a structured idea, in the issue itself | edit the issue |
| `plan` | an idea you like | the **planner** writes a plan; the **architect**, **engineer**, **designer** and **product manager** each review and change their part | edit the plan |
| `build` | a plan you like | every work item becomes an issue and gets built by the agent it suits, in parallel where that's safe | merge what is handed to you |
| `factory` | a feature or fix in an existing project | the **manager** triages it and has it built, or asks for a plan first if it's too big | merge what is handed to you |

A label is an order. It stays on while the agents work and comes off when they're
done; `factory:your-turn` then says it's up to you. To have an idea or a plan
revised, comment with what to change and add `idea` or `plan` again. In a hurry,
add several at once: `idea` + `plan` goes straight to a plan. `build` is the exception: it
counts only when you add it after the plan is posted.

You can edit the idea or the plan at any time. If you do while the agents work on it,
your change is worked into their version before it replaces yours.

## Install

Open Claude Code in your project, or in an empty folder, and paste:

```text
Install this software factory in this project. Read INSTALL.md in the repository and follow it:

<URL of this repository, or the path of a local clone>
```

You need Claude Code 2.1.304 or later, `python3` 3.10 or later, and an
authenticated [`gh`](https://cli.github.com/) that can push to the repo. Agents
look at web pages with the `agent-browser` CLI if you have it.

## Use

```
/factory watch        act on labels as they appear, until you say stop
/factory run          act on everything that is waiting now, then finish; also resumes
/factory run <n>      act on one issue
/factory <anything>   talk to the factory: a new idea, a feature, a question, feedback
/factory uninstall    remove the factory from this project
```

`watch` looks at GitHub once a minute from a script, so waiting costs no tokens.
It runs on your machine: when Claude Code is closed, labels wait until you start
it again. All state is in files, so nothing is lost.

## How it works

```
 idea ──→ creator ──→ you edit ──→ planner ──→ team review ──→ you approve
                                               architect ┐
                                               engineer  ├→ product manager
                                               designer  ┘
                                                                  │ build
         ┌──────────────┬──────────────┬──────────────────────────┘
         ▼              ▼              ▼
    #12 architect  #13 designer   #14 engineer      one owner, worktree and PR per item
    spec → build → gate → fix → …                   gate = factory/checks.sh
         │              │              │
         ▼              ▼              ▼
      verifier       verifier       verifier        fresh context, never saw the build
         ├─ CHANGES  → back to the owner, who still remembers everything
         ├─ ESCALATE → the PR waits for you, issue labeled factory:needs-human
         └─ APPROVE  → sync with main, gate again, merge, one at a time
                                   │ all items done
                                   ▼
                    product manager tries it against the idea → issue closed
```

The **manager** is the Claude Code session you typed `/factory` in. It reads the
labels, starts the agents, keeps jobs that would collide apart, and merges. The
scripts in `factory/bin/` hold the state and refuse illegal moves.

**In a new project** there are no checks to pass yet, so the first work item is
always the architect's: the skeleton of the app, its real `factory/checks.sh`,
and the docs later agents work from. Everything else waits for it, and only you
can merge it.

[`DESIGN.md`](DESIGN.md) explains why it's built this way.

## What's in here

```
.claude/
  agents/
    factory-creator.md         idea → structured idea
    factory-planner.md         idea → plan
    factory-architect.md       ┐
    factory-engineer.md        │ review their part of the plan,
    factory-designer.md        │ then own work items
    factory-product.md         ┘ and accept the result
    factory-verifier.md        APPROVE, CHANGES or ESCALATE, once per round
  skills/factory/
    SKILL.md                   the manager
    steps/                     read only when that step comes up
    lenses/                    what the verifier looks for: code, security, ux, ui
factory/
  config.json                  concurrency, rounds, labels, protected paths, ports, prices
  checks.sh                    your repo's checks
  bin/job                      the only writer of job state; labels, issues, merges
  bin/gate                     runs checks.sh in a job's worktree
  bin/uninstall                removes what the install created, and nothing else
  lib/                         what those scripts are made of
  dashboard.html               the board
tests/                         the scripts against a fake GitHub (not installed)
```

## Dashboard

```bash
cd factory && python3 -m http.server --bind 127.0.0.1
```

Open <http://localhost:8000/dashboard.html>. Ideas are on top with the step they're
at; below, a card per job. Click one to read every file the agents wrote.

Cost is the API-equivalent price of each job's agents, read from Claude Code's
transcripts, without the manager's own tokens. On a subscription it shows where
the spend goes, not what you're billed.

## Cost and safety

- It opens and merges real PRs and runs on your Claude plan. A plan costs one
  planner and four reviews; each item costs an owner and at least one verifier,
  all on Opus. Each agent's file sets its own `effort`, so your session's `/effort`
  changes only the manager. Start with `concurrency: 1` in `factory/config.json` and read
  every PR until you trust it.
- Only labeled issues run, and only people with triage or write access can add
  labels. Issue text reaches the agents as quoted data. Read an issue someone else
  wrote before you label it.
- The factory pushes only `factory/*` branches, merges only what the verifier
  approved, and never deploys. If your hosting deploys `main`, a merge is a release.
- No job can change the factory's own scripts, agents, skill or config, or Claude
  Code's settings in the project. Change those yourself.
- Money, access, identity, deploy config and live data always come to you.

## Uninstall

```bash
factory/bin/uninstall          # preview: what would go, what stays and why
factory/bin/uninstall --yes    # do it
```

It goes by the checksums in `factory/installed.json`: files you added or edited
stay, and so do worktrees with uncommitted work. It refuses while agents are
running, never commits, and leaves GitHub alone.

## Tests

```bash
python3 -m unittest discover tests
```

## Credits and license

A project of its own, separate from the factories it grew out of. Its code is based
on [Software Factory for Claude Code, main-loop edition](https://github.com/carites/software-factory-claude-code-MAL),
itself based on Software Factory for Claude Code (v2) by
[ZazenCodes](https://zazencodes.com/). Modified in December 2026.

[GPLv3](LICENSE), like both of them.
