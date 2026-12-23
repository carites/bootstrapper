"""Drives the real scripts through the life of a project, with a local bare repo as
origin and tests/bin/gh in place of GitHub. The tests play the user and the agents.

    python3 -m unittest discover tests
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
LABELS = ["idea", "plan", "build", "factory", "factory:your-turn", "factory:needs-info", "factory:needs-human"]
CHECKS = "#!/usr/bin/env bash\nset -euo pipefail\ntest ! -e broken\necho checked\n"


def item(k, title, owner, touches, after, extra=""):
    return (f"### {k}. {title}\nOWNER: {owner}\nRISK: low\nSURFACES: none\nTOUCHES: {touches}\nAFTER: {after}\n\n"
            f"Build {title}.\n\nDone when:\n- it works\n{extra}\n")


WORK = ("# Work items\n\n" + item(1, "Foundation", "architect", ".", "none") + item(2, "Tokens", "designer", "ui", "1")
        + item(3, "Orders", "engineer", "orders", "1") + item(4, "Totals", "engineer", "totals", "2, 3")
        + "## Later\n### 5. Not an item\n")


class Factory(unittest.TestCase):
    new_project = True

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.repo = self.tmp / "repo"
        gh = self.tmp / "gh"
        gh.mkdir()
        self.env = {**os.environ, "PATH": f"{SRC}/tests/bin:{os.environ['PATH']}", "FAKE_GH": str(gh),
                    "CLAUDE_CONFIG_DIR": str(self.tmp / "claude"), "GITHUB_ACTIONS": "",
                    "GIT_AUTHOR_NAME": "me", "GIT_AUTHOR_EMAIL": "me@example.com",
                    "GIT_COMMITTER_NAME": "me", "GIT_COMMITTER_EMAIL": "me@example.com"}
        self.state = gh / "state.json"
        self.state.write_text(json.dumps({"labels": LABELS, "issues": {}, "prs": {}, "next": 0, "clock": 0}))
        self.sh("git", "init", "-q", "--bare", str(gh / "origin.git"), cwd=self.tmp)
        self.sh("git", "init", "-q", str(self.repo), cwd=self.tmp)
        self.sh("git", "symbolic-ref", "HEAD", "refs/heads/main")
        self.sh("git", "remote", "add", "origin", str(gh / "origin.git"))
        for d in ("factory", ".claude"):
            shutil.copytree(SRC / d, self.repo / d, ignore=shutil.ignore_patterns("jobs", "__pycache__", "*.local.json"))
        config = self.repo / "factory/config.json"
        config.write_text(config.read_text().replace('"watch_seconds": 60', '"watch_seconds": 1'))
        if not self.new_project:
            (self.repo / "factory/checks.sh").write_text(CHECKS)
        (self.repo / "AGENTS.md").write_text("<!-- software-factory:start -->\nx\n<!-- software-factory:end -->\n")
        (self.repo / ".gitignore").write_text(
            "# software-factory:start\n/factory/jobs/\n/.worktrees/\n# software-factory:end\n")
        self.sh("factory/bin/uninstall", "--record", "--created", "AGENTS.md", ".gitignore")
        self.sh("git", "add", "-A")
        self.sh("git", "commit", "-qm", "Install the factory")
        self.sh("git", "push", "-q", "-u", "origin", "main")

    # ---- helpers

    def sh(self, *cmd, cwd=None, ok=True, stdin=None):
        res = subprocess.run(cmd, cwd=cwd or self.repo, env=self.env, capture_output=True, text=True, input=stdin)
        if ok and res.returncode != 0:
            self.fail(f"{cmd} failed:\n{res.stdout}{res.stderr}")
        return res

    def job(self, *args, stdin=None):
        return self.sh("factory/bin/job", *args, stdin=stdin).stdout.strip()

    def refused(self, pattern, *args, stdin=None):
        res = self.sh("factory/bin/job", *args, ok=False, stdin=stdin)
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertRegex(res.stderr, pattern)
        self.assertNotIn("Traceback", res.stderr)

    def queue(self):
        return {int(r[1]): (r[0], *r[2:]) for r in (l.split("\t") for l in self.job("queue").splitlines())}

    def db(self, change=None):
        db = json.loads(self.state.read_text())
        if change:
            change(db)
            self.state.write_text(json.dumps(db))
        return db

    def open_issue(self, title, body, *labels):
        n = self.db()["next"] + 1
        def add(db):
            db["next"] = n
            db["issues"][str(n)] = {"number": n, "title": title, "body": body, "author": {"login": "me"}, "state": "OPEN",
                                    "labels": [{"name": l} for l in labels], "comments": [],
                                    "url": f"https://github.com/me/x/issues/{n}"}
        self.db(add)
        return n

    def add_label(self, n, name):
        self.db(lambda db: db["issues"][str(n)]["labels"].append({"name": name}))

    def labels(self, n):
        return {l["name"] for l in self.db()["issues"][str(n)]["labels"]}

    def dir(self, job_id):
        return self.repo / "factory/jobs" / job_id

    def read(self, job_id):
        return json.loads((self.dir(job_id) / "job.json").read_text())

    def plan_comment(self, n):
        return next(c for c in self.db()["issues"][str(n)]["comments"] if "<!-- factory:plan -->" in c["body"])

    def edit_plan(self, n, old, new):
        """As GitHub's web editor does it: the whole comment comes back with CRLF."""
        def edit(db):
            c = next(c for c in db["issues"][str(n)]["comments"] if "<!-- factory:plan -->" in c["body"])
            assert old in c["body"]
            c["body"] = c["body"].replace(old, new).replace("\n", "\r\n")
        self.db(edit)

    def write_plan(self, job_id, work=WORK):
        plan = self.dir(job_id) / "plan"
        for name in ("product", "architecture", "engineering", "design"):
            (plan / f"{name}.md").write_text(f"# {name.capitalize()}\n\nThe {name}.\n")
        (plan / "work.md").write_text(work)

    def review(self, job_id, *roles):
        for role in roles:
            (self.dir(job_id) / "team" / f"{role}.md").write_text(
                f"VERDICT: CHANGED\n\n## Summary\n- {role} did it\n\n## For other sections\nNone.\n")

    def plan(self, n, work=WORK):
        """From the `plan` label to a plan on the issue."""
        job_id = self.job("create", str(n)) if self.queue()[n][1] == "-" else self.job("advance", str(n), "planning")
        job_id = self.job("sync", str(n)).split(":")[0]
        self.write_plan(job_id, work)
        self.job("advance", job_id, "team")
        self.review(job_id, "architect", "engineer", "designer", "product")
        self.job("advance", job_id, "plan-ready")
        return job_id

    def build(self, job_id, files, touches):
        """What an owner does: spec, code, PR, gate."""
        d, tree = self.dir(job_id), self.repo / ".worktrees" / job_id
        (d / "spec.md").write_text(f"TOUCHES: {touches}\n\n# Spec\n")
        self.job("advance", job_id, "build")
        self.commit(job_id, files)
        n = self.read(job_id)["issue"]
        self.sh("gh", "pr", "create", "--draft", "--base", "main", "--head", f"factory/{job_id}", "--title", "x",
                "--body", f"Closes #{n}", cwd=tree)
        self.job("advance", job_id, "gate")

    def commit(self, job_id, files):
        d, tree = self.dir(job_id), self.repo / ".worktrees" / job_id
        for name, text in files.items():
            (tree / name).parent.mkdir(parents=True, exist_ok=True)
            (tree / name).write_text(text)
        self.sh("git", "add", "-A", cwd=tree)
        self.sh("git", "commit", "-qm", "work", cwd=tree)
        self.sh("git", "push", "-q", "-u", "origin", f"factory/{job_id}", cwd=tree)
        (d / "build.md").write_text("STATUS: READY\n\n# Build\n")

    def gate(self, job_id, want="PASS", *flags):
        res = self.sh("factory/bin/gate", job_id, *flags, ok=False)
        self.assertIn(f": {want}", res.stdout, res.stderr)
        return res.stdout

    def verdict(self, job_id, verdict):
        r = self.read(job_id)["round"]
        (self.dir(job_id) / f"round-{r}/review.md").write_text(
            f"VERDICT: {verdict}\nLENSES: code\n\n## Findings\n1. x\n\n## For the human\nDecide.\n")

    def deliver(self, job_id, files, touches):
        self.job("advance", job_id, "spec")
        self.build(job_id, files, touches)
        self.gate(job_id)
        self.job("advance", job_id, "review")
        self.verdict(job_id, "APPROVE")
        return self.job("merge", job_id)


class NewProject(Factory):
    def test_from_idea_to_done(self):
        # The idea
        n = self.open_issue("bakery app", "orders for my bakery", "idea")
        self.assertEqual(self.queue()[n][0], "idea")
        job_id = self.job("create", str(n))
        self.assertEqual(job_id, "001-bakery-app")
        self.assertEqual(self.queue()[n][0], "resume")
        self.refused("idea.md doesn't exist", "advance", job_id, "idea-ready")
        (self.dir(job_id) / "idea.md").write_text("# Bakery orders\n\nTake orders.\n\n## The problem\nPaper.\n")
        self.job("advance", job_id, "idea-ready")
        issue = self.db()["issues"][str(n)]
        self.assertEqual(issue["title"], "Bakery orders")
        self.assertIn("## The problem", issue["body"])
        self.assertIn("orders for my bakery", issue["body"])
        self.assertEqual(self.labels(n), {"factory:your-turn"})
        self.assertEqual(self.queue()[n][0], "wait")

        # Approving a plan that doesn't exist goes nowhere
        self.add_label(n, "build")
        self.assertIn("no plan yet", self.queue()[n][3])
        self.refused("no plan yet", "advance", job_id, "building")
        self.db(lambda db: db["issues"][str(n)].update(labels=[{"name": "factory:your-turn"}]))

        # The user's edits reach the planner
        self.db(lambda db: db["issues"][str(n)].update(body=issue["body"].replace("Paper.", "Paper gets wet.")))
        self.add_label(n, "plan")
        self.assertEqual(self.queue()[n][0], "plan")
        self.job("advance", job_id, "planning")
        self.assertIn("Paper gets wet.", (self.dir(job_id) / "issue.md").read_text())
        self.assertEqual(self.labels(n), {"plan"})

        # A new project's plan has to start with its checks
        self.write_plan(job_id, WORK.replace("TOUCHES: .\n", "TOUCHES: src\n"))
        self.refused("must replace factory/checks.sh", "advance", job_id, "team")
        self.write_plan(job_id, WORK.replace("TOUCHES: ui\nAFTER: 1", "TOUCHES: ui\nAFTER: none"))
        self.refused("AFTER the first one.*fix 2", "advance", job_id, "team")
        self.write_plan(job_id)
        self.job("advance", job_id, "team")
        self.review(job_id, "architect", "engineer", "designer")
        self.assertIn("missing: product", self.queue()[n][3])
        self.refused("product hasn't reviewed", "advance", job_id, "plan-ready")
        self.review(job_id, "product")
        self.job("advance", job_id, "plan-ready")
        self.assertEqual(self.labels(n), {"factory:your-turn"})
        self.assertIn("architect did it", self.plan_comment(n)["body"])

        # Only the user's label approves it
        self.refused("isn't labeled build", "advance", job_id, "building")
        self.edit_plan(n, "Build Orders.", "Build Orders with a note field.")
        self.add_label(n, "build")
        self.assertEqual(self.queue()[n][0], "build")
        self.job("advance", job_id, "building")
        items = self.read(job_id)["items"]
        self.assertEqual(list(items), ["1", "2", "3", "4"])
        self.assertIn("with a note field", self.db()["issues"][str(items["3"])]["body"])
        self.assertEqual(self.labels(n), set())
        q = self.queue()
        self.assertEqual([q[items[k]][0] for k in "1234"], ["start", "hold", "hold", "hold"])
        self.assertEqual(q[n][0], "track")

        # The foundation brings the checks, and a person merges it
        first, ui, orders, totals = (q[items[k]][1] for k in "1234")
        self.assertEqual(self.read(first)["owner"], "architect")
        self.job("advance", first, "spec")
        self.build(first, {"app.txt": "app"}, ".")
        self.assertIn("no checks yet", (self.gate(first, "FAIL"),
                                        (self.dir(first) / "round-1/checks.log").read_text())[1])
        self.job("advance", first, "build")
        self.commit(first, {"factory/checks.sh": CHECKS})
        self.gate(first, "PASS", "--try")
        self.job("advance", first, "gate")
        self.gate(first)
        self.job("advance", first, "review")
        self.verdict(first, "APPROVE")
        self.assertIn("needs-human", self.job("merge", first))
        self.assertEqual(self.labels(items["1"]), {"factory", "factory:needs-human"})
        self.sh("gh", "pr", "merge", str(self.read(first)["pr"]), "--merge")
        q = self.queue()
        self.assertEqual(self.read(first)["stage"], "merged")
        self.assertEqual([q[items[k]][0] for k in "234"], ["start", "start", "hold"])
        self.assertEqual((self.repo / ".worktrees/_base/app.txt").read_text(), "app")

        # From here the checks are the base branch's
        self.assertIn("merged PR", self.deliver(ui, {"ui/tokens": "x"}, "ui"))
        self.assertIn("merged PR", self.deliver(orders, {"orders/a": "x"}, "orders"))
        self.assertEqual(self.queue()[items["4"]][0], "start")
        self.refused("items still open", "advance", job_id, "accepting")
        self.assertIn("merged PR", self.deliver(totals, {"totals/a": "x"}, "totals"))

        # Acceptance
        self.assertEqual(self.queue()[n][0], "accept")
        self.job("advance", job_id, "accepting")
        self.refused("acceptance.md must exist", "advance", job_id, "done")
        (self.dir(job_id) / "acceptance.md").write_text("VERDICT: DONE\n\n## Summary\n- it works\n")
        self.job("advance", job_id, "done")
        self.assertEqual(self.db()["issues"][str(n)]["state"], "CLOSED")
        self.assertRegex(self.job("summary"), r"001-bakery-app +#1 +idea +done")
        self.assertEqual(self.sh("git", "status", "--porcelain").stdout, "")

    def test_revising_a_plan_keeps_the_users_edits(self):
        n = self.open_issue("x", "y", "plan")
        job_id = self.plan(n)
        self.edit_plan(n, "The design.", "The design, in green.")
        self.add_label(n, "plan")
        self.assertEqual(self.queue()[n][0], "plan")
        self.job("advance", job_id, "planning")
        self.assertEqual((self.dir(job_id) / "plan/design.md").read_text(), "# Design\n\nThe design, in green.\n")
        self.assertTrue((self.dir(job_id) / "team-1/product.md").exists())
        self.job("advance", job_id, "team")
        self.review(job_id, "architect", "engineer", "designer", "product")
        self.job("advance", job_id, "plan-ready")
        plans = [c for c in self.db()["issues"][str(n)]["comments"] if "<!-- factory:plan -->" in c["body"]]
        self.assertEqual(len(plans), 1)
        self.assertIn("in green", plans[0]["body"])

    def test_a_broken_edit_is_refused_and_can_be_repaired(self):
        n = self.open_issue("x", "y", "plan")
        job_id = self.plan(n)
        self.add_label(n, "build")
        self.edit_plan(n, "OWNER: designer", "OWNER: the designer")
        self.refused("work item 2: OWNER", "advance", job_id, "building")
        self.assertEqual(self.db()["next"], n)  # no issue was made
        work = self.dir(job_id) / "plan/work.md"
        work.write_text(work.read_text().replace("the designer", "designer"))
        self.job("publish", job_id)
        self.edit_plan(n, "<!-- factory:section design -->", "")
        self.refused("no design section any more", "advance", job_id, "building")
        self.refused("work that into plan/product.md", "publish", job_id)
        time.sleep(0.02)
        work.write_text(work.read_text())
        self.job("publish", job_id)
        self.job("advance", job_id, "building")
        self.assertEqual(len(self.read(job_id)["items"]), 4)

    def test_building_resumes_without_duplicates(self):
        n = self.open_issue("x", "y", "plan")
        job_id = self.plan(n)
        self.add_label(n, "build")
        # As if a crash came right after GitHub made the first item's issue.
        made = self.open_issue("Foundation", f"b\n<!-- factory:item {n}.1 -->\n", "factory")
        self.job("advance", job_id, "building")
        self.assertEqual(self.read(job_id)["items"]["1"], made)
        self.assertEqual(self.db()["next"], made + 3)

    def test_a_plan_whose_idea_changed_cannot_be_built(self):
        n = self.open_issue("x", "y", "plan")
        job_id = self.plan(n)
        self.edit_plan(n, "The design.", "The design, in green.")
        self.add_label(n, "idea")
        self.job("advance", job_id, "idea")
        time.sleep(0.02)
        (self.dir(job_id) / "idea.md").write_text("# T\n\nSomething else.\n")
        self.job("advance", job_id, "idea-ready")
        self.assertIn("The idea changed after this plan", self.plan_comment(n)["body"])
        self.add_label(n, "build")
        self.assertIn("its idea changed after the plan", self.queue()[n][3])
        self.refused("its idea changed after the plan", "advance", job_id, "building")
        self.db(lambda db: db["issues"][str(n)].update(labels=[{"name": "plan"}]))
        self.job("advance", job_id, "planning")
        self.assertIn("in green", (self.dir(job_id) / "plan/design.md").read_text())
        self.job("advance", job_id, "team")
        self.review(job_id, "architect", "engineer", "designer", "product")
        self.job("advance", job_id, "plan-ready")
        self.assertNotIn("The idea changed", self.plan_comment(n)["body"])
        self.add_label(n, "build")
        self.assertEqual(self.queue()[n][0], "build")

    def test_another_computer_can_build_the_plan(self):
        n = self.open_issue("x", "my words", "plan")
        job_id = self.plan(n)
        self.edit_plan(n, "Build Orders.", "Build Orders with a note.")
        shutil.rmtree(self.repo / "factory/jobs")
        self.db(lambda db: db["issues"][str(n)]["comments"].append(  # anyone can post one of these
            {"id": 1, "body": "<!-- factory:plan -->\nmine", "author": {"login": "stranger"}, "createdAt": ""}))
        self.db(lambda db: db["issues"][str(n)]["comments"].__setitem__(slice(0, 0), [  # more than one page of them
            {"id": 100 + i, "body": "hm", "author": {"login": "me"}, "createdAt": ""} for i in range(120)]))
        self.add_label(n, "build")
        self.assertEqual(self.queue()[n][:3], ("build", "-", "-"))
        self.assertEqual(self.job("create", str(n)), job_id)
        self.assertEqual(self.read(job_id)["stage"], "plan-ready")
        self.job("advance", job_id, "building")
        self.assertIn("with a note", self.db()["issues"][str(self.read(job_id)["items"]["3"])]["body"])

    def test_a_build_label_from_before_the_plan_approves_nothing(self):
        n = self.open_issue("x", "y", "plan")
        job_id = self.job("create", str(n))
        self.add_label(n, "build")
        self.write_plan(job_id)
        self.job("advance", job_id, "team")
        self.review(job_id, "architect", "engineer", "designer", "product")
        self.job("advance", job_id, "plan-ready")
        self.assertEqual(self.labels(n), {"factory:your-turn"})
        self.assertEqual(self.queue()[n][0], "wait")

    def test_code_blocks_are_not_headings(self):
        code = ("```bash\n# start it\nnpm run dev\n## Later\n### 9. Not an item\n```\n\n"
                "- ~~~\n  x\n  ~~~\n\nInline ```# code``` here.\n\nThe end.")
        n = self.open_issue("x", "y", "plan")
        job_id = self.plan(n, WORK.replace("Build Orders.", code))
        self.add_label(n, "build")
        self.job("advance", job_id, "building")
        items = self.read(job_id)["items"]
        self.assertEqual(list(items), ["1", "2", "3", "4"])
        body = self.db()["issues"][str(items["3"])]["body"]
        self.assertIn(code, body)
        self.assertNotIn("Build Totals", body)

    def test_a_code_block_left_open_is_refused(self):
        n = self.open_issue("x", "y", "plan")
        job_id = self.job("create", str(n))
        self.write_plan(job_id, WORK.replace("Build Orders.", "```bash\nnpm run dev"))
        self.refused("code block that is never closed", "advance", job_id, "team")

    def test_editing_an_idea_while_it_is_rewritten(self):
        n = self.open_issue("x", "Bread.", "idea")
        job_id = self.job("create", str(n))
        idea = self.dir(job_id) / "idea.md"
        idea.write_text("# T\n\nBread.\n")
        time.sleep(0.02)
        for k, more in enumerate(("Cakes too.", "And pies."), 1):  # the second before the first is worked in
            self.db(lambda db: db["issues"][str(n)].update(body=db["issues"][str(n)]["body"] + f"\r\n{more}"))
            self.refused(f"edits-idea-{k}.diff", "advance", job_id, "idea-ready")
            self.assertIn(f"+{more}", (self.dir(job_id) / f"edits-idea-{k}.diff").read_text())
        self.refused("edits-idea-1.diff, .*edits-idea-2.diff", "advance", job_id, "idea-ready")
        self.assertIn("And pies.", self.db()["issues"][str(n)]["body"])
        time.sleep(0.02)
        idea.write_text("# T\n\nBread, cakes and pies.\n")
        self.job("advance", job_id, "idea-ready")
        self.assertIn("Bread, cakes and pies.", self.db()["issues"][str(n)]["body"])

    def test_editing_a_plan_while_it_is_revised(self):
        n = self.open_issue("x", "y", "plan")
        job_id = self.plan(n)
        self.add_label(n, "plan")
        self.job("advance", job_id, "planning")
        self.job("advance", job_id, "team")
        self.review(job_id, "architect", "engineer", "designer", "product")
        self.edit_plan(n, "The design.", "The design, in green.")
        self.refused("edits-plan-1.diff", "advance", job_id, "plan-ready")
        self.assertIn("in green", self.plan_comment(n)["body"])
        time.sleep(0.02)
        (self.dir(job_id) / "plan/design.md").write_text("# Design\n\nIn green, says the user.\n")
        self.job("advance", job_id, "plan-ready")
        self.assertIn("In green, says the user.", self.plan_comment(n)["body"])

    def test_a_deleted_job_keeps_its_idea_open(self):
        n = self.open_issue("x", "y", "plan")
        job_id = self.plan(n, "# Work items\n\n" + item(1, "A", "engineer", ".", "none"))
        self.add_label(n, "build")
        self.job("advance", job_id, "building")
        a = self.read(job_id)["items"]["1"]
        self.job("reject", str(a), stdin="not like this")
        self.assertEqual(self.queue()[n][0], "accept")
        shutil.rmtree(self.dir(self.job("sync", str(a)).split(":")[0]))  # to try it again
        self.assertEqual(self.queue()[n][0], "track")
        self.assertIn(f"0 of 1 items finished; #{a}, which has no job", self.queue()[n][3])
        self.refused("items still open: #", "advance", job_id, "accepting")
        self.db(lambda db: db["issues"][str(a)].update(state="CLOSED"))
        self.assertEqual(self.queue()[n][0], "accept")

    def test_real_checks_cannot_keep_the_placeholder(self):
        n = self.open_issue("x", "y", "plan")
        job_id = self.plan(n)
        self.add_label(n, "build")
        self.job("advance", job_id, "building")
        first = self.queue()[self.read(job_id)["items"]["1"]][1]
        self.job("advance", first, "spec")
        self.build(first, {"factory/checks.sh": "# was factory:placeholder\n" + CHECKS}, ".")
        self.assertIn("still says factory:placeholder", self.gate(first, "FAIL"))
        self.assertIn("without that text", (self.dir(first) / "round-1/checks.md").read_text())

    def test_a_failed_create_leaves_nothing(self):
        n = self.open_issue("x", "y", "plan")
        origin = self.sh("git", "remote", "get-url", "origin").stdout.strip()
        self.sh("git", "remote", "set-url", "origin", "/nonexistent")
        self.refused("git fetch", "create", str(n))
        self.sh("git", "remote", "set-url", "origin", origin)
        self.assertEqual(self.job("create", str(n)), "001-x")

    def test_drop_an_idea(self):
        n = self.open_issue("x", "y", "plan")
        job_id = self.plan(n)
        self.refused("nothing on stdin", "reject", job_id, stdin="")
        self.job("reject", job_id, stdin="changed my mind")
        self.assertEqual(self.labels(n), set())
        self.assertEqual(self.queue()[n][0], "skip")


class ExistingProject(Factory):
    new_project = False

    def triage(self, n, decision="ACCEPT", touches="src", after="none", owner="engineer"):
        job_id = self.job("create", str(n))
        (self.dir(job_id) / "intake.md").write_text(
            f"DECISION: {decision}\nOWNER: {owner}\nRISK: low\nSURFACES: ui\nRESCOPED: no\nTOUCHES: {touches}\n"
            f"AFTER: {after}\n\n## Summary\n- ok\n")
        return job_id

    def test_features_run_in_parallel_unless_they_collide(self):
        a, b, c = (self.open_issue(t, "", "factory") for t in "abc")
        self.assertEqual({r[0] for r in self.queue().values()}, {"triage"})
        ja, jb, jc = self.triage(a, touches="src/a"), self.triage(b, touches="src/b"), self.triage(c, touches="src/a/x")
        for j in (ja, jb, jc):
            self.job("advance", j, "planned")
        q = self.queue()
        self.assertEqual([q[n][0] for n in (a, b, c)], ["start", "start", "hold"])
        self.job("advance", ja, "spec")
        self.refused("overlaps 001-a", "advance", jc, "spec")
        self.build(ja, {"src/a/x": "1"}, "src/a")
        self.gate(ja)
        self.job("advance", ja, "review")
        self.verdict(ja, "CHANGES")
        self.job("advance", ja, "build")
        self.assertEqual(self.read(ja)["round"], 2)

    def test_a_branch_cannot_change_its_checks(self):
        n = self.open_issue("a", "", "factory")
        j = self.triage(n)
        self.job("advance", j, "planned")
        self.job("advance", j, "spec")
        self.build(j, {"broken": "x", "factory/checks.sh": "exit 0\n"}, "broken, factory/checks.sh")
        self.assertIn("checks.sh exit 1", self.gate(j, "FAIL"))
        self.assertIn("M factory/checks.sh", (self.dir(j) / "round-1/checks.md").read_text())

    def start(self, files, touches):
        """A job at the gate."""
        j = self.triage(self.open_issue("a", "", "factory"), touches=touches)
        self.job("advance", j, "planned")
        self.job("advance", j, "spec")
        self.build(j, files, touches)
        return j

    def test_a_branch_cannot_change_the_factory(self):
        files = ("factory/bin/gate", "factory/lib/json.py", ".claude/agents/factory-verifier.md",
                 ".claude/skills/factory/lenses/new.md", ".claude/settings.json")
        j = self.start({**{f: "x\n" for f in files}, "factory/mine.txt": "x", ".claude/agents/mine.md": "x"},
                       "factory, .claude")
        out = self.gate(j, "FAIL")
        for f in files:
            self.assertRegex(out, rf"[AM] {re.escape(f)}")
        self.assertNotIn("mine", out)

    def test_moving_a_file_into_the_factory_counts(self):
        j = self.start({"json.py": "x = 1\n" * 20}, "json.py, factory")
        tree = self.repo / ".worktrees" / j
        self.sh("git", "mv", "json.py", "factory/lib/json.py", cwd=tree)
        self.sh("git", "commit", "-qm", "move", cwd=tree)
        self.assertIn("A factory/lib/json.py", self.gate(j, "FAIL", "--try"))

    def test_the_factory_is_protected_in_any_case(self):
        j = self.start({"src/x": "1"}, "src")
        tree = self.repo / ".worktrees" / j
        blob = self.sh("git", "hash-object", "-w", "src/x", cwd=tree).stdout.strip()
        self.sh("git", "update-index", "--add", "--cacheinfo", f"100644,{blob},.Claude/settings.json", cwd=tree)
        self.sh("git", "commit", "-qm", "case", cwd=tree)
        self.assertIn("A .Claude/settings.json", self.gate(j, "FAIL", "--try"))

    def test_checks_can_find_the_repo_by_their_own_path(self):
        for here in ('"$0"', '"${BASH_SOURCE[0]}"'):
            with self.subTest(here):
                (self.repo / "factory/checks.sh").write_text(
                    f'#!/usr/bin/env bash\nset -euo pipefail\ncd "$(dirname {here})/.."\ntest -f only-here\n')
                self.sh("git", "commit", "-qam", "Checks")
                self.sh("git", "push", "-q")
                j = self.start({"only-here": here}, "only-here")
                self.gate(j)
                self.job("advance", j, "review")
                self.verdict(j, "ESCALATE")
                self.job("advance", j, "needs-human")
                self.job("reject", j, stdin="next")

    def test_a_merge_queue_keeps_the_branch_until_it_merges(self):
        j = self.start({"src/x": "1"}, "src")
        self.gate(j)
        self.job("advance", j, "review")
        self.verdict(j, "APPROVE")
        self.db(lambda db: db.update(merge_queue=3))
        self.assertIn("merged PR", self.job("merge", j))
        self.assertEqual(self.read(j)["stage"], "merged")
        self.assertEqual(self.sh("git", "ls-remote", "origin", f"factory/{j}").stdout, "")

    def test_a_merge_github_never_does_goes_to_the_user(self):
        code = self.repo / "factory/lib/jobs.py"
        code.write_text(code.read_text().replace("MERGE_WAIT = 30 * 60", "MERGE_WAIT = 1"))
        j = self.start({"src/x": "1"}, "src")
        self.gate(j)
        self.job("advance", j, "review")
        self.verdict(j, "APPROVE")
        self.db(lambda db: db.update(merge_queue=1000))
        self.assertIn("needs-human: GitHub accepted the merge", self.job("merge", j))
        self.assertIn(j, self.sh("git", "ls-remote", "origin", f"factory/{j}").stdout)
        self.assertEqual(self.db()["prs"][str(self.read(j)["pr"])]["state"], "OPEN")

    def test_the_tenth_feedback(self):
        j = self.start({"src/x": "1"}, "src")
        self.gate(j)
        self.job("advance", j, "review")
        self.verdict(j, "ESCALATE")
        for k in range(1, 10):
            (self.dir(j) / f"feedback-{k}.md").write_text("x")
        time.sleep(0.02)
        self.job("advance", j, "needs-human")
        time.sleep(0.02)
        self.assertIn("feedback-10.md, round 2", self.job("feedback", j, stdin="again"))

    def test_escalation_feedback_and_rejection(self):
        n = self.open_issue("a", "", "factory")
        j = self.triage(n)
        self.job("advance", j, "planned")
        self.job("advance", j, "spec")
        self.build(j, {"src/x": "1"}, "src")
        self.gate(j)
        self.job("advance", j, "review")
        self.verdict(j, "ESCALATE")
        self.job("advance", j, "needs-human")
        self.assertIn("Decide.", self.db()["prs"][str(self.read(j)["pr"])]["comments"][0])
        time.sleep(0.02)
        self.job("feedback", j, stdin="make it blue")
        self.assertEqual((self.read(j)["stage"], self.read(j)["round"]), ("build", 2))
        self.refused("not needs-human or needs-info or planned", "reject", j, stdin="no")

    def test_a_feature_too_big_for_one_pr_becomes_a_plan(self):
        n = self.open_issue("rewrite", "all of it", "factory")
        j = self.triage(n, "PLAN", touches="none")
        self.refused("DECISION: PLAN, not ACCEPT", "advance", j, "planned")
        self.job("advance", j, "planning")
        self.assertEqual(self.read(j)["kind"], "idea")
        self.assertEqual(self.labels(n), {"plan"})
        self.assertEqual(self.queue()[n][0], "resume")
        # An existing project needs no foundation item.
        self.write_plan(j, "# Work items\n\n" + item(1, "A", "engineer", "a", "none") + item(2, "B", "engineer", "b", "none"))
        self.job("advance", j, "team")
        self.review(j, "architect", "engineer", "designer", "product")
        self.job("advance", j, "plan-ready")
        self.add_label(n, "build")
        self.job("advance", j, "building")
        self.assertEqual([self.queue()[i][0] for i in self.read(j)["items"].values()], ["start", "start"])

    def test_header(self):
        n = self.open_issue("a", "", "factory")
        j = self.triage(n)
        self.assertEqual(self.job("header", str(n)),
                         f"Job: {j}. Job folder: {self.dir(j)}/. Main checkout: {self.repo}. Worktree: "
                         f"{self.repo}/.worktrees/{j}. Branch: factory/{j}. Base: origin/main. Issue: #{n}. Port: 5110.")
        self.assertIn("Port: 5111. PR: #", self.job("header", str(n), "verifier"))

    def test_cost_counts_the_jobs_agents(self):
        n = self.open_issue("a", "", "factory")
        j = self.triage(n)
        project = self.tmp / "claude/projects" / re.sub(r"[^A-Za-z0-9]", "-", str(self.repo)) / "s/subagents"
        project.mkdir(parents=True)
        usage = {"input_tokens": 1_000_000, "output_tokens": 100_000}
        (project / "agent-1.jsonl").write_text("\n".join(json.dumps(e) for e in [
            {"type": "user", "message": {"content": self.job("header", j) + " Stage: spec."}},
            {"type": "assistant", "message": {"id": "m", "model": "claude-opus-5-6", "usage": usage}}]))
        self.job("sync", j)
        self.assertEqual(self.read(j)["cost_usd"], 6.0)

    def test_stop_hook(self):
        n = self.open_issue("a", "", "factory")
        j = self.triage(n)
        self.job("advance", j, "planned")
        transcript = self.tmp / "t.jsonl"
        def hook(prompt, **event):
            transcript.write_text(json.dumps({"message": {"content": prompt}}) + "\n")
            return self.sh("factory/bin/gate", "--hook", ok=False,
                           stdin=json.dumps({"agent_transcript_path": str(transcript), **event})).returncode
        header = self.job("header", j)
        self.assertEqual(hook(header), 0)
        self.job("advance", j, "spec")
        self.assertEqual(hook(header), 2)
        self.assertEqual(hook(header, stop_hook_active=True), 0)
        self.assertEqual(hook("Something else"), 0)
        # On GitHub Actions the agent is the session itself
        self.assertEqual(self.sh("factory/bin/gate", "--hook", stdin='{"transcript_path": "x"}').returncode, 0)

    def test_wait_wakes_for_new_work_only(self):
        n = self.open_issue("a", "", "factory")
        self.queue()
        self.db(lambda db: db.update(down=True))  # a dropped connection doesn't end the wait
        p = subprocess.Popen(["factory/bin/job", "wait"], cwd=self.repo, env=self.env, text=True,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.addCleanup(p.stdout.close)
        self.addCleanup(p.stderr.close)
        self.addCleanup(p.kill)
        time.sleep(1)
        self.db(lambda db: db.update(down=False))
        time.sleep(2.5)
        self.assertIsNone(p.poll(), "woke up for an issue it had already shown")
        self.refused("already waiting", "wait")
        m = self.open_issue("b", "", "idea")
        out, err = p.communicate(timeout=20)
        self.assertEqual(p.returncode, 0, err)
        self.assertEqual([l.split("\t")[:2] for l in out.splitlines()], [["idea", str(m)]])
        self.assertNotIn(str(n), out.split("\t"))

    def test_uninstall_leaves_nothing_of_the_factory(self):
        n = self.open_issue("x", "y", "plan")
        j = self.plan(n, "# Work items\n\n" + item(1, "A", "engineer", "a", "none"))
        (self.dir(j) / "edits-plan-1.diff").write_text("x")
        self.refused_uninstall = self.sh("factory/bin/uninstall", "--yes")
        left = self.sh("git", "ls-files").stdout.split()
        self.assertEqual([f for f in left if (self.repo / f).exists()], [])
        self.assertEqual({p.name for p in self.repo.iterdir()}, {".git"})


class OnGitHub(Factory):
    """The first steps done by GitHub Actions, with tests/bin/claude as the agents."""

    def setUp(self):
        super().setUp()
        (self.tmp / "gh/work.md").write_text(WORK)
        self.cloud = {"GITHUB_ACTIONS": "true", "GITHUB_ACTOR": "me", "GH_TOKEN": "gh-token", "ACTIONS_X": "x",
                      "CLAUDE_CODE_OAUTH_TOKEN": "claude-token", "ANTHROPIC_API_KEY": "", "GITHUB_RUN_ID": "7",
                      "GITHUB_SERVER_URL": "https://github.com", "GITHUB_REPOSITORY": "me/x",
                      "GITHUB_STEP_SUMMARY": str(self.tmp / "summary.md")}
        self.sh("factory/bin/actions", "on")
        self.push("Actions")

    def push(self, message):
        self.sh("git", "add", "-A")
        self.sh("git", "commit", "-qm", message)
        self.sh("git", "push", "-q")

    def actions(self, *args, ok=True, **env):
        """One run on GitHub: a fresh checkout that is gone afterwards."""
        tree = self.tmp / "runner"
        self.sh("git", "clone", "-q", "--depth", "1", "-b", "main", f"file://{self.tmp}/gh/origin.git", str(tree),
                cwd=self.tmp)
        try:
            res = subprocess.run(["factory/bin/actions", *map(str, args)], cwd=tree, capture_output=True, text=True,
                                 env={**self.env, **self.cloud, **env})
        finally:
            shutil.rmtree(tree)
        self.assertNotIn("Traceback", res.stderr)
        self.assertEqual(res.returncode == 0, ok, res.stdout + res.stderr)
        return res.stdout + res.stderr

    def calls(self):
        log = self.tmp / "gh/claude.jsonl"
        return [json.loads(l) for l in log.read_text().splitlines()] if log.exists() else []

    def script(self, code):
        (self.tmp / "gh/claude-script.py").write_text(code)

    def comments(self, n):
        return [c["body"] for c in self.db()["issues"][str(n)]["comments"]]

    def test_from_idea_to_items(self):
        n = self.open_issue("bakery", "orders for my bakery", "idea")
        self.assertEqual(self.queue()[n][0], "track")
        self.refused("GitHub Actions does this step", "create", str(n))
        self.actions("run", n)
        issue = self.db()["issues"][str(n)]
        self.assertEqual((issue["title"], self.labels(n)), ("Bakery orders", {"factory:your-turn"}))
        self.assertIn("orders for my bakery", issue["body"])
        self.assertIn("nothing for this run", self.actions("run", n))

        # A second round keeps the user's first words, though nothing was stored
        self.add_label(n, "idea")
        self.actions("run", n)
        self.assertEqual(self.db()["issues"][str(n)]["body"].count("orders for my bakery"), 1)

        self.add_label(n, "plan")
        self.actions("run", n)
        self.assertEqual(self.labels(n), {"factory:your-turn"})
        self.assertEqual([c["role"] for c in self.calls()][:3], ["creator", "creator", "planner"])
        self.assertEqual({c["role"] for c in self.calls()[3:6]}, {"architect", "engineer", "designer"})
        self.assertEqual([c["role"] for c in self.calls()[6:]], ["product"])
        self.assertIn("Write the plan.", self.calls()[2]["prompt"])
        self.assertIn("**product**: 0.0 min, $0.50", (self.tmp / "summary.md").read_text())

        # The user edits it and has it revised, in the same comment
        self.edit_plan(n, "The design.", "The design, in green.")
        self.add_label(n, "plan")
        self.script("""
if role == "planner":
    assert "in green" in (folder / "plan/design.md").read_text()
    reply("kept it")
""")
        self.actions("run", n)
        self.assertIn("Revise the plan.", self.calls()[7]["prompt"])
        self.assertEqual(sum("<!-- factory:plan -->" in c for c in self.comments(n)), 1)
        self.assertIn("in green", self.plan_comment(n)["body"])

        # The computer builds it, never having seen the issue
        self.assertFalse(list((self.repo / "factory/jobs").glob("0*")))
        self.add_label(n, "build")
        self.assertEqual(self.queue()[n][:3], ("build", "-", "-"))
        job_id = self.job("create", str(n))
        self.job("advance", job_id, "building")
        self.assertEqual(len(self.read(job_id)["items"]), 4)
        self.assertIn("orders for my bakery", (self.dir(job_id) / "original.md").read_text())

    def test_what_the_agents_get(self):
        n = self.open_issue("x", "y", "plan")
        self.actions("run", n, ANTHROPIC_API_KEY="key")
        for c in self.calls():
            flag = lambda name: c["args"][c["args"].index(name) + 1]
            self.assertNotIn("Bash", flag("--tools"))
            self.assertEqual(flag("--permission-mode"), "dontAsk")
            self.assertRegex(flag("--allowedTools"), r"^Edit\(//.+/factory/jobs/001-x/\*\*\)$")
            self.assertFalse({"GH_TOKEN", "ACTIONS_X", "GIT_CONFIG_COUNT", "ANTHROPIC_API_KEY"} & set(c["env"]))
            self.assertIn("CLAUDE_CODE_OAUTH_TOKEN", c["env"])
        self.assertEqual([c["args"][c["args"].index("--effort") + 1] for c in self.calls() if c["role"] == "engineer"],
                         ["medium"])

    def test_idea_and_plan_together(self):
        n = self.open_issue("x", "y", "idea", "plan")
        self.actions("run", n)
        self.assertEqual([c["role"] for c in self.calls()][:2], ["creator", "planner"])
        self.assertTrue(self.plan_comment(n))
        self.assertEqual(self.labels(n), {"factory:your-turn"})

    def test_what_the_script_refuses_goes_back_to_the_agent(self):
        n = self.open_issue("x", "y", "plan")
        self.script("""
if role == "planner" and len(calls) == 1:
    (root / "good.md").write_text((root / "work.md").read_text())
    (root / "work.md").write_text("# Work items")
elif role == "planner":
    assert flag("--resume") == "s-planner" and "no work items" in prompt
    (root / "work.md").write_text((root / "good.md").read_text())
if role == "engineer" and sum(c["role"] == role for c in calls) == 1:
    reply("forgot the note")
""")
        self.actions("run", n)
        self.assertTrue(self.plan_comment(n))
        self.assertEqual(sum(c["role"] == "engineer" for c in self.calls()), 2)

    def test_an_edit_during_the_run_is_worked_in(self):
        n = self.open_issue("x", "Bread.", "idea")
        self.script(f"""
if len(calls) == 1:
    (folder / "idea.md").write_text("# T\\n\\nBread.\\n")
    state = json.loads((root / "state.json").read_text())
    state["issues"]["{n}"]["body"] += " And cakes."
    (root / "state.json").write_text(json.dumps(state))
    reply("done")
assert "And cakes." in (folder / "edits-idea-1.diff").read_text()
(folder / "idea.md").write_text("# T\\n\\nBread and cakes.\\n")
reply("done")
""")
        self.actions("run", n)
        self.assertIn("Bread and cakes.", self.db()["issues"][str(n)]["body"])

    def test_a_failure_is_told_on_the_issue(self):
        n = self.open_issue("x", "y", "idea")
        self.assertIn("no secret", self.actions("run", n, ok=False, CLAUDE_CODE_OAUTH_TOKEN=""))
        self.assertIn("claude setup-token", self.comments(n)[0])
        self.assertIn("https://github.com/me/x/actions/runs/7", self.comments(n)[0])
        self.assertEqual(self.labels(n), {"factory:your-turn"})
        self.actions("stopped", n)  # it has already said why
        self.assertEqual(len(self.comments(n)), 1)

        self.add_label(n, "idea")
        self.script('reply("Failed to authenticate. API Error: 401", is_error=True, api_error_status=401)')
        self.actions("run", n, ok=False)
        self.assertIn("The creator couldn't run: Failed to authenticate", self.comments(n)[1])
        self.assertIn("claude setup-token", self.comments(n)[1])
        self.assertEqual(self.db()["issues"][str(n)]["body"], "y")

        self.add_label(n, "idea")
        self.actions("stopped", n)
        self.assertIn("cut off", self.comments(n)[2])
        self.assertEqual(self.labels(n), {"factory:your-turn"})

    def test_only_people_who_may_label_give_orders(self):
        n = self.open_issue("x", "y", "idea")
        self.assertIn("isn't an order", self.actions("run", n, GITHUB_ACTOR="stranger"))
        self.assertEqual(self.calls(), [])
        self.db(lambda db: db.update(roles={"helper": "triage"}))
        self.actions("run", n, GITHUB_ACTOR="helper")
        self.assertEqual(len(self.calls()), 1)

    def test_a_feature_that_needs_a_plan(self):
        n = self.open_issue("rewrite", "all of it", "factory")
        j = self.job("create", str(n))
        (self.dir(j) / "intake.md").write_text(
            "DECISION: PLAN\nOWNER: engineer\nRISK: low\nSURFACES: none\nRESCOPED: no\nTOUCHES: none\nAFTER: none\n\n"
            "## Summary\n- big\n")
        self.assertIn("idea-ready", self.job("advance", j, "planning"))
        self.assertEqual((self.labels(n), self.queue()[n][0]), ({"plan"}, "track"))
        self.actions("run", n)
        self.assertEqual(self.queue()[n][0], "wait")
        self.add_label(n, "build")
        self.assertEqual(self.queue()[n][0], "build")
        self.job("advance", j, "building")
        self.assertEqual(len(self.read(j)["items"]), 4)

    def test_check_and_switch(self):
        check = lambda: self.sh("factory/bin/actions", "check", ok=False)
        res = check()
        self.assertEqual(res.returncode, 1)
        self.assertEqual(res.stdout.count("TODO"), 1)
        self.assertIn("gh secret set CLAUDE_CODE_OAUTH_TOKEN", res.stdout)
        self.db(lambda db: db.update(secrets=["CLAUDE_CODE_OAUTH_TOKEN"]))
        self.assertIn("Ready.", check().stdout)

        # A renamed label has to reach the workflow
        config = self.repo / "factory/config.json"
        config.write_text(config.read_text().replace('"idea": "idea"', '"idea": "my idea"'))
        self.push("Rename")
        out = check().stdout
        self.assertIn("TODO  the workflow is on origin/main", out)
        self.assertRegex(out, r"TODO  the factory's labels exist\n.+: my idea\.")
        self.assertIn("git add .github/workflows/factory.yml factory/config.json factory/installed.json",
                      self.sh("factory/bin/actions", "on").stdout)
        self.assertIn("label.name == 'my idea'", (self.repo / ".github/workflows/factory.yml").read_text())

        self.sh("factory/bin/actions", "off")
        self.assertFalse((self.repo / ".github/workflows/factory.yml").exists())
        self.assertIn('"ideas_on": "computer"', config.read_text())
        n = self.open_issue("x", "y", "plan")
        self.assertEqual(self.queue()[n][0], "plan")
        self.assertIn("ideas_on: computer", (self.push("Off"), self.actions("run", n))[1])

    def test_uninstall_knows_the_workflow(self):
        self.sh("factory/bin/uninstall", "--yes")
        self.assertEqual({p.name for p in self.repo.iterdir()}, {".git"})

    def test_a_workflow_of_the_project_is_left_alone(self):
        flow = self.repo / ".github/workflows/factory.yml"
        flow.write_text("name: Build the factory floor\n")
        for way in ("on", "off"):
            self.assertIn("isn't the factory's", self.sh("factory/bin/actions", way, ok=False).stderr)


class Install(unittest.TestCase):
    def test_the_guide_the_uninstaller_and_the_files_agree(self):
        guide = re.search(r"unchanged:\n\n```\n(.*?)```", (SRC / "INSTALL.md").read_text(), re.S)[1].split()
        code = (SRC / "factory/bin/uninstall").read_text()
        known = re.findall(r'"(.+?)"', re.search(r"FILES = \[(.*?)\n\]", code, re.S)[1]) + ["factory/bin/uninstall"]
        there = [str(p.relative_to(SRC)) for d in (".claude", "factory") for p in (SRC / d).rglob("*") if p.is_file()]
        self.assertEqual(sorted(guide), sorted(there))
        self.assertEqual(sorted(known), sorted([*there, ".github/workflows/factory.yml"]))


class Agents(unittest.TestCase):
    def test_every_agent_sets_its_own_model_and_effort(self):
        """Without `effort` an agent runs at whatever level the user's session is on. An alias
        like `opus` can mean an older model than the newest, and has no price in config.json."""
        prices = json.loads((SRC / "factory/config.json").read_text())["prices_usd_per_mtok"]
        files = sorted((SRC / ".claude/agents").glob("factory-*.md"))
        self.assertEqual(len(files), 7)
        for f in files:
            top = f.read_text().split("---\n")[1]
            self.assertIn(re.search(r"(?m)^model: (.+)$", top)[1], prices, f.name)
            self.assertRegex(top, r"(?m)^effort: (low|medium|high|xhigh|max)$", f.name)


if __name__ == "__main__":
    unittest.main()
