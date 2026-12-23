# Install the software factory

You are a coding agent installing this factory into the user's project, or
starting a new one with it. Copy what's generic, adapt what's repo-specific,
verify it, and report. Work in the project's root.

The source is <https://github.com/carites/bootstrapper>. Read its files whole, with
`curl -fsSL https://raw.githubusercontent.com/carites/bootstrapper/main/<path>`: a
tool that summarizes web pages drops details you need. If the user gave you the path
of a local clone instead, use that.

## 0. Check the project

Stop and tell the user if any of these fail:

- `claude --version` is 2.1.304 or later, and `python3 --version` 3.10 or later.
  The scripts use only the standard library.
- `gh auth status` shows a user who can push to the repo and manage its labels.
- None of the files in step 1 already exist. If one does, show the user the
  clash and ask before overwriting. Note which ones did: step 4 needs them.

Note too whether `.gitignore` and `AGENTS.md` or `CLAUDE.md` exist yet. Then see
which case this is:

**An existing project.** It has code, an `origin` on GitHub, and a default branch
(`gh repo view --json defaultBranchRef`) that exists there.

**A new project**: an empty or nearly empty folder. Set up what is missing. Ask for
the repository's name and whether it is private (suggest private) before you
create anything on GitHub:

```bash
git init && git symbolic-ref HEAD refs/heads/main
gh repo create <name> --private --source .
```

**A project with a `.github/workflows/factory.yml` of its own**: GitHub Actions mode
needs that name. Tell the user, if they want that mode.

**A project that already has another software factory** (there is a
`.claude/agents/factory-loop.md`, a `.claude/agents/spec-writer.md` or a
`factory/bin/route`): stop and tell the user. That is a separate product which uses
the same folders, the same `/factory` command and the same `factory` label, so the
two can't share a project. Don't change, upgrade or remove it.

## 1. Copy

Copy these files to the same paths in the project, unchanged:

```
.claude/skills/factory/SKILL.md
.claude/skills/factory/steps/triage.md
.claude/skills/factory/steps/work-items.md
.claude/skills/factory/steps/team.md
.claude/skills/factory/steps/job.md
.claude/skills/factory/steps/spec.md
.claude/skills/factory/steps/build.md
.claude/skills/factory/steps/browser.md
.claude/skills/factory/steps/accept.md
.claude/skills/factory/lenses/code.md
.claude/skills/factory/lenses/security.md
.claude/skills/factory/lenses/ux.md
.claude/skills/factory/lenses/ui.md
.claude/agents/factory-creator.md
.claude/agents/factory-planner.md
.claude/agents/factory-architect.md
.claude/agents/factory-engineer.md
.claude/agents/factory-designer.md
.claude/agents/factory-product.md
.claude/agents/factory-verifier.md
factory/config.json
factory/checks.sh
factory/bin/job
factory/bin/gate
factory/bin/actions
factory/bin/uninstall
factory/lib/core.py
factory/lib/ideas.py
factory/lib/jobs.py
factory/lib/workflow.yml
factory/dashboard.html
```

```bash
SRC=https://raw.githubusercontent.com/carites/bootstrapper/main  # or the path of a local clone
for f in <the paths above>; do
  mkdir -p "$(dirname "$f")"
  case "$SRC" in
    http*) curl -fsSL "$SRC/$f" -o "$f" ;;
    *)     cp "$SRC/$f" "$f" ;;
  esac
done
chmod +x factory/checks.sh factory/bin/job factory/bin/gate factory/bin/actions factory/bin/uninstall
```

Don't copy anything else: `README.md`, `DESIGN.md`, `INSTALL.md`, `LICENSE` and
`tests/` belong to the factory's own repository.

## 2. Adapt

**`factory/checks.sh`.**

- *New project*: leave it exactly as it is. Its `factory:placeholder` line tells
  the factory that the first work item has to write the checks.
- *Existing project*: replace the placeholder, that line included, with the real
  checks: install dependencies if a fresh worktree needs them, then lint,
  typecheck, tests and build, whichever the project has. Find them in
  `AGENTS.md`, `CLAUDE.md`, `package.json` scripts, `Makefile`, `pyproject.toml`
  and CI config. The script runs with a job's worktree as its working directory.
  It must be non-interactive, must not rewrite files (no `--fix`, no
  `--update-snapshots`), and must exit non-zero on any failure. Keep
  `set -euo pipefail`, and leave the text `factory:placeholder` out, comments included.

**`factory/config.json`.**

- `base_branch`: the default branch.
- `merge_method`: `merge`, `squash` or `rebase`, one the repo allows
  (`gh api repos/{owner}/{repo} --jq '{allow_merge_commit, allow_squash_merge, allow_rebase_merge}'`).
- `labels`: if the project already uses `idea`, `plan` or `build` for something
  else (`gh label list`), ask the user for other names and change them here.
- `protected_paths`: existing files of the project no job may change, usually none.
  The factory's own files are always protected. Don't add the project's tests:
  features legitimately change those, and the verifier catches weakened ones. They
  are fnmatch patterns, so `*` also matches `/`.
- `ports`: move `base` if the project already uses ports 5100–5199.
- Leave the rest unless the user asks.

**Project knowledge** (existing project only; in a new one the architect's first
item writes the docs these would point to). The steps and lenses are general on
purpose. Tailor them to the stack without changing their structure, file names,
header lines or the verdict formats. In `.claude/skills/factory/`:

- `steps/triage.md`: one line under **Decide, per issue** saying what the project
  is for. Under **Plan what runs in parallel**, this project's collision points:
  the files nearly every feature changes and the contracts other code builds on.
- `lenses/security.md`: this project's hot spots (its auth, its data access rules,
  its payment and webhook code, where user input meets queries or HTML).
- `lenses/ui.md`: where the design tokens, theme and shared components live.
- `lenses/ux.md`: the kinds of users the app has.
- `.claude/agents/factory-verifier.md`: what a human must always see in this
  project, added to the ESCALATE list.

**`AGENTS.md`** (or `CLAUDE.md`, whichever the project uses; create `AGENTS.md` if
neither exists). Every agent reads it. In an existing project make sure it says:

- how to set up a fresh checkout (install dependencies, env files to copy);
- how to start the dev server on a given port, if the project has one;
- the validation commands, matching `factory/checks.sh`;
- whether the app is live and what a merge to the base branch sets off.

Then add this section at the end, after a blank line. Keep the two marker lines:
the uninstaller removes exactly what is between them, so put nothing of the
project's own in there.

```markdown
<!-- software-factory:start -->
## Software factory

GitHub issues are built by agents, started with `/factory run` or `/factory watch`
in Claude Code. Labels: `idea` (structure it), `plan` (plan it), `build` (the plan
is approved), `factory` (build this one feature). One owner agent and one PR per
job, judged by a separate verifier. State is in `factory/jobs/` (gitignored);
`factory/bin/job` is its only writer. Checks: `factory/checks.sh`. Dashboard:
`cd factory && python3 -m http.server --bind 127.0.0.1`, then open
http://localhost:8000/dashboard.html.

Each job works in its own git worktree, a full checkout of the repo at
`.worktrees/<job-id>` (gitignored). A tool run from the repo root that doesn't
read `.gitignore` sees those copies too; exclude `.worktrees/` in its config.

To remove the factory: `factory/bin/uninstall` shows what would go,
`factory/bin/uninstall --yes` does it. It comes from
https://github.com/carites/bootstrapper, which explains how it works.
<!-- software-factory:end -->
```

**`.gitignore`.** Append this block after a blank line, markers included, even if
the project already ignores one of the paths:

```gitignore
# software-factory:start
/factory/jobs/
/.worktrees/
# software-factory:end
```

Ignore only these two, never `.claude/` or `factory/`: everything you copied in
step 1 is part of the project and gets committed.

**Labels.** Create them on GitHub, with the names from `config.json`:

```bash
gh label create idea --color C5DEF5 --description "Factory: turn this into a structured idea"
gh label create plan --color BFD4F2 --description "Factory: plan this idea"
gh label create build --color 0E8A16 --description "Factory: the plan is approved, build it"
gh label create factory --color 5319E7 --description "Factory: build this feature or fix"
gh label create factory:your-turn --color FBCA04 --description "An idea or plan is ready for you to edit"
gh label create factory:needs-info --color FBCA04 --description "The factory asked the author a question"
gh label create factory:needs-human --color D93F0B --description "The factory needs a human decision on the PR"
```

**Where the first steps run.** Ask the user, and wait for the answer:

> Ideas can be structured and planned **on your computer**, while `/factory watch` is
> running, or **on GitHub Actions**, at any time and also from your phone. GitHub needs
> one secret that you set yourself: a token of your Claude subscription, or an API key.
> In a private repository the runs also use your included Actions minutes. Building
> happens on your computer either way. You can change this later.

- *On your computer*, or no preference: nothing to do.
- *On GitHub Actions*:
  1. A workflow in any branch can read the secret, so everyone who can push to the
     repository could use the user's Claude token. If the user isn't alone there, say so
     and let them decide.
  2. Show them what is coming, so they know their part:

     > 1. I add the workflow and push it with the rest of the install, when you say yes.
     > 2. You run two commands in a terminal of your own, to give GitHub a Claude token.
     > 3. I check that everything is in place.
     > 4. You label an issue `idea` and we watch the first run.

  3. With the labels in `config.json` final, run `factory/bin/actions on`. It writes
     `.github/workflows/factory.yml` and sets `ideas_on` in `config.json`. Both get
     committed with the rest. The other steps come after the push, in step 5.

## 3. Verify

1. *Existing project*: in the project root, `bash factory/checks.sh` exits 0. If it
   fails there, no job can ever pass: fix the script (not the project) or tell the
   user what's broken. *New project*: it exits 1 and says `factory:placeholder`.
2. `factory/bin/job --help` prints its usage, and `python3 -m json.tool factory/config.json`
   succeeds.
3. The agents have only these frontmatter keys: `name`, `description`, `tools`,
   `model`, `effort`, and `hooks` on the architect, engineer, designer and product. Claude
   Code ignores unknown keys without a warning.
4. `git check-ignore factory/jobs/x .worktrees/x` prints both paths, and
   `git status --porcelain --untracked-files=all` lists every file from step 1.

## 4. Record the install

Run this last, once every file has its final content:

```bash
factory/bin/uninstall --record
```

It writes `factory/installed.json`: each file the install created, with a
checksum. The uninstaller deletes only what is listed there and unchanged, so
the record has to be honest:

- `--existed <path>` for each file from step 1 that the project already had and
  the user let you overwrite. The uninstaller will never delete it.
- `--created <path>` for `.gitignore`, `AGENTS.md` or `CLAUDE.md` when you
  created the file.
- `--ours <path>` for files already committed by an earlier install of the
  Bootstrapper.

It refuses when a committed file isn't accounted for. Don't guess then: look at
`git log -- <path>`. If you change a factory file after this, record again. Never
write the manifest by hand, and don't record again later just because the user
edited a factory file: that would mark their edits as the factory's.

Check it with `factory/bin/uninstall`, which only previews: it must list every
file from step 1 and nothing of the user's.

## 5. Hand over

Stay on the branch the user is on. Commit the install there with a one-line
message and show the user the diff. Ask before pushing: the install must be on
`origin/<base_branch>` before the first run, since every job branches from there.
Once it is pushed, `factory/bin/job queue` must run without an error.

**If the user chose GitHub Actions, the install isn't finished yet.** Take them through
these steps one at a time, and wait for each to be done before the next:

1. **The push.** If GitHub refuses it for lack of the `workflow` scope, ask them to run
   `gh auth refresh -s workflow` in a terminal, and push again.
2. **What is missing.** Run `factory/bin/actions check`. Do what you can of what it
   lists; only the sign-in should be left.
3. **The sign-in, which is theirs to do.** Send them this, with the folder filled in:

   > Open a terminal of your own (not this chat: the token works like a password) and run:
   >
   > ```bash
   > cd <the project's folder>
   > claude setup-token                        # opens the browser, then prints a token
   > gh secret set CLAUDE_CODE_OAUTH_TOKEN     # paste the token when it asks
   > ```
   >
   > Copy the whole token, even if it wraps onto a second line. To pay per use with an
   > API key instead, run only `gh secret set ANTHROPIC_API_KEY`. Tell me when it's done.

   Never ask for the token and never run these for them. If they paste it in the chat,
   tell them to make a new one: what is in a chat isn't secret any more.
4. **The check.** Run `factory/bin/actions check` again, until it ends with `Ready.` It
   sees that the secret exists, not that it works: only a run shows that.
5. **The first run.** Offer to try it with an idea of theirs; don't make one up. When the
   issue has the label `idea`, `gh run list --workflow factory.yml --limit 1` shows the
   run. When it ends, the structured idea is the issue's text. If it failed, the reason
   is in a comment on the issue: fix it with them and add the label again.
6. **For later.** Tell them that the token lasts a year, that a failed run always says
   why on the issue, and that the whole guide is in the Bootstrapper's README, under
   "Set up GitHub Actions mode": <https://github.com/carites/bootstrapper#set-up-github-actions-mode-step-by-step>.

Then tell the user, in a few lines:

- Run `/model claude-opus-5-6`, then `/factory watch`. The session has to stay open; when it
  is closed, labels simply wait. In GitHub Actions mode `idea` and `plan` don't need
  it, `build` and `factory` do.
- **To start something new**: open an issue with the idea in a few words and label
  it `idea`, or type `/factory` and the idea. Edit what comes back, label it
  `plan`, edit the plan, label it `build`.
- **For a small feature or fix**: label an issue `factory`.
- In a new project the first PR sets up the app and its checks, and waits for them
  to merge it. Everything else follows from there.
- `factory:your-turn` and `factory:needs-human` mark what waits on them. Approve a
  PR by merging it, or say what to change with `/factory <anything>`.
- Claude Code asks before it runs commands it has no permission for, and a
  question nobody answers stops the factory. Offer to allow `factory/bin/job` and
  `factory/bin/gate` in `.claude/settings.json`; the rest is their choice.
- The agents' `Stop` hook runs only once they have trusted the project folder in
  Claude Code.
- To start carefully, set `concurrency` to 1 in `factory/config.json` and read
  every PR until they trust it.
