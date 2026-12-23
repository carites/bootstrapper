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

https://github.com/carites/bootstrapper
```

You need Claude Code 2.1.304 or later, `python3` 3.10 or later, and an
authenticated [`gh`](https://cli.github.com/) that can push to the repo. Agents
look at web pages with the `agent-browser` CLI if you have it.

The installer asks where the first steps should run: on your computer or on GitHub
Actions. If you choose GitHub Actions, it takes you through the
[setup, step by step](#set-up-github-actions-mode-step-by-step).

## Where the first steps run

Structuring an idea and planning it only read the project and write on the issue, so
GitHub can do them without your computer. Building always happens on your computer.

| | On your computer (default) | On GitHub Actions |
|---|---|---|
| `idea` and `plan` work | while `/factory watch` is running | any time, also from your phone |
| `build` and `factory` work | while `/factory watch` is running | the same: they need your computer |
| You set up | nothing | one secret, once a year |
| Claude usage | your plan | your plan, or an API key |
| GitHub's cost | none | none in a public repository; in a private one the runs use your included Actions minutes |
| You follow it in | the dashboard | the repository's **Actions** tab |

### Set up GitHub Actions mode, step by step

**With Claude:** say "GitHub Actions" when the installer asks, or, in a project that
already has the factory, type `/factory move the first steps to GitHub Actions`. Claude
does steps 1, 2 and 4 with you. Step 3 is always yours, because it involves a password.

**By hand**, in a terminal in the project's folder:

**Step 1. Turn it on.** This writes the workflow and sets `ideas_on` in
`factory/config.json`.

```bash
factory/bin/actions on
```

**Step 2. Commit and push it to your default branch.** GitHub runs only the workflow
that is there.

```bash
git add .github/workflows/factory.yml factory/config.json factory/installed.json
git commit -m "Factory: ideas on GitHub Actions"
git push
```

If GitHub refuses the push and mentions the `workflow` scope, run
`gh auth refresh -s workflow` and push again.

**Step 3. Let GitHub use your Claude subscription.** Use a terminal of your own, not a
chat with Claude: the token works like a password.

```bash
claude setup-token                        # opens the browser, then prints a token
gh secret set CLAUDE_CODE_OAUTH_TOKEN     # paste the token when it asks
```

Copy the whole token, even if it wraps onto a second line. To pay per use with an API
key instead, run only `gh secret set ANTHROPIC_API_KEY`.

**Step 4. Check it.** Each line says `ok`, or `TODO` with what to do. Repeat until it
ends with `Ready.`

```bash
factory/bin/actions check
```

**Step 5. Try it.** Open an issue with a rough idea and add the label `idea`. The run
shows up in the repository's **Actions** tab. When it's done, the structured idea is the
issue's text and the label `factory:your-turn` is on. Edit it, add `plan`, and the plan
comes as a comment.

**Step 6. Build.** When you like the plan, add `build` and run `/factory watch` on your
computer.

If something goes wrong:

- **A run failed.** It says why on the issue and takes the label off. Fix the cause and
  add the label again.
- **"GitHub can't sign in to Claude".** The token is wrong, or its year is over: repeat
  step 3.
- **No run starts.** Run `factory/bin/actions check`.
- **You want to go back.** Run `factory/bin/actions off`, then commit and push what it
  names.

The agents there have no shell and no access to GitHub, and can write only in their own
working folder. A script checks what they wrote and posts it.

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
it again. All state is in files, so nothing is lost. In GitHub Actions mode only
`build` and `factory` labels wait for it.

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
  config.json                  concurrency, rounds, labels, where ideas run, ports, prices
  checks.sh                    your repo's checks
  bin/job                      the only writer of job state; labels, issues, merges
  bin/gate                     runs checks.sh in a job's worktree
  bin/actions                  the first steps on GitHub Actions: on, off, check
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
the spend goes, not what you're billed. What GitHub Actions did isn't on the board:
each run's summary in the Actions tab has its cost.

## Cost and safety

- It opens and merges real PRs and runs on your Claude plan. A plan costs one
  planner and four reviews; each item costs an owner and at least one verifier,
  all on Opus 5.6. Each agent's file sets its own `model` and `effort`, so your session's
  `/model` and `/effort` change only the manager. Start with `concurrency: 1` in `factory/config.json` and read
  every PR until you trust it.
- Only labeled issues run, and only people with triage or write access can add
  labels. Issue text reaches the agents as quoted data. Read an issue someone else
  wrote before you label it.
- The factory pushes only `factory/*` branches, merges only what the verifier
  approved, and never deploys. If your hosting deploys `main`, a merge is a release.
- In GitHub Actions mode your Claude token is a secret of the repository. Anyone who
  can push to it can write a workflow that uses that secret, so use this mode only
  where you trust everyone with write access.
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
