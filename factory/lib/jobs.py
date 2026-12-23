"""Jobs: one issue, one worktree, one pull request.

  intake ──→ planned ──→ spec ──→ build ──→ gate ──→ review ──→ merging ──→ merged

A job comes from an issue labeled `factory` (triaged by the manager) or from an
approved plan (starts at `planned`). The manager and every owner call this at the
same time, so it also decides which jobs may run side by side.
"""

import re
import subprocess
import time
from pathlib import Path

from core import (BASE, BASE_TREE, BIN, CHECKS, CONFIG, JOBS, LABELS, MARKER, REPO, RISKS, ROLES, SURFACES, WORKTREES, Refused,
                  bootstrapping, check_paths, comment, cost_usd, covers, everything, fetch_base, fetch_issue,
                  first_line, gh, gh_json, header, is_idea, job_dir, label, listed, lock, now, operator, plan_lock,
                  require, run, save, section, write_issue_md)

TRANSITIONS = {
    "intake": {"needs-info", "rejected", "planned"},
    "needs-info": {"intake", "rejected"},
    "planned": {"spec", "rejected"},
    "spec": {"build", "planned"},
    "build": {"gate", "needs-human"},
    "gate": {"review", "build", "needs-human"},
    "review": {"merging", "build", "needs-human"},
    "merging": {"needs-human"},
    "needs-human": {"build", "rejected"},
}
TERMINAL = {"merged", "rejected"}
# Any unfinished job can move to merged once its PR is merged on GitHub,
# whether the factory merged it or a person did mid-round.
WAITING = {"needs-info", "needs-human"}
# Stages that hold a concurrency slot.
ACTIVE = {"spec", "build", "gate", "review", "merging"}
# Stages that reserve the job's TOUCHES paths: its branch may still merge.
RESERVING = ACTIVE | {"needs-human"}
CONCURRENCY = CONFIG["concurrency"]
VERDICTS = {"APPROVE", "CHANGES", "ESCALATE"}
MERGE_WAIT = 30 * 60  # seconds GitHub gets to do a merge it accepted


def blank():
    return {"kind": "job", "idea": None, "owner": None, "pr": None, "pr_url": None, "stage": "intake",
            "round": 0, "round_limit": CONFIG["max_rounds"], "intake": None, "after": [], "touches": [],
            "gate": None, "review": None}


def branch_of(job):
    return f"factory/{job['id']}"


def tree_of(job):
    return str(WORKTREES / job["id"])


def all_jobs():
    return [read_plan(j) for j in everything() if not is_idea(j)]


def header_line(job, verifier=False):
    """The start of every prompt. Agents find their files by it, and `cost_usd` finds the agents."""
    port = CONFIG["ports"]["base"] + CONFIG["ports"]["step"] * int(job["id"].split("-")[0]) + verifier
    line = f"Job: {job['id']}. Job folder: {job_dir(job['id'])}/. Main checkout: {REPO}. "
    if is_idea(job):
        line += f"Code: {BASE_TREE}. "
    else:
        line += f"Worktree: {tree_of(job)}. Branch: {branch_of(job)}. Base: origin/{BASE}. "
    line += f"Issue: #{job['issue']}. Port: {port}."
    if verifier:
        line += f" PR: #{job['pr']}. Review round {job['round']}."
    return line


def round_dir(job, n=None):
    return job_dir(job["id"]) / f"round-{n or job['round']}"


def git(job, *args, check=True):
    return run(["git", *args], cwd=tree_of(job), check=check)


def commit_of(job):
    return git(job, "rev-parse", "HEAD").stdout.strip()


# ---- The parallel plan -----------------------------------------------------
#
# intake.md (written at triage, or from the approved plan) and spec.md (written by
# the job's owner, which has read the code) declare what a job touches:
#
#   TOUCHES: src/auth, src/api/user.ts     files or directories; `.` is the whole repo
#   AFTER: #12, #14                        issues that must be merged first (intake.md only)


def read_plan(job):
    """Fill `after` and `touches` from the job's files while it isn't started."""
    if job["stage"] in {"intake", "planned"}:
        d = job_dir(job["id"])
        intake = header(d / "intake.md") if (d / "intake.md").exists() else {}
        # A spec outlives a job that went back to `planned`, and knows better.
        source = header(d / "spec.md") if (d / "spec.md").exists() else intake
        job["after"] = listed(intake.get("AFTER"))
        job["touches"] = listed(source.get("TOUCHES"))
    return job


def overlap(a, b):
    """Paths two jobs have in common: the narrower one of each colliding pair."""
    return sorted({y if covers(x, y) else x for x in a for y in b if covers(x, y) or covers(y, x)})


def collisions(job, touches, jobs):
    """Why `touches` can't change now: other jobs that reserve the same paths."""
    out = []
    for other in jobs:
        if other["id"] != job["id"] and other["stage"] in RESERVING:
            shared = overlap(touches, other.get("touches", []))
            if shared:
                out.append(f"overlaps {other['id']} ({other['stage']}) on {', '.join(shared)}")
    return out


def in_cycle(job, jobs):
    """True when following AFTER from `job` leads back to it."""
    by_issue = {j["issue"]: j for j in jobs}
    todo, seen = list(job["after"]), set()
    while todo:
        ref = todo.pop().lstrip("#")
        if ref == str(job["issue"]):
            return True
        if ref not in seen and ref.isdigit() and int(ref) in by_issue:
            seen.add(ref)
            todo += by_issue[int(ref)].get("after", [])
    return False


def check_plan(job, jobs):
    check_paths(job["touches"], "the plan")
    bad = [a for a in job["after"] if not re.fullmatch(r"#?\d+", a)]
    require(not bad, f"AFTER: {', '.join(bad)} isn't a list of issue numbers like #12, #14")
    known = {j["issue"] for j in jobs}
    missing = [a for a in job["after"] if int(a.lstrip("#")) not in known]
    require(not missing, f"AFTER names issues without a job: {', '.join(missing)}. Create their jobs first")
    require(not in_cycle(job, jobs), f"AFTER is circular: following it from #{job['issue']} leads back to it")


def blockers(job, jobs):
    """Why a planned job can't start next to the others. Empty when it can."""
    try:
        check_plan(job, jobs)
    except Refused as e:
        return [f"fix intake.md: {e}"]
    by_issue = {j["issue"]: j for j in jobs}
    out = []
    for ref in job["after"]:
        other = by_issue[int(ref.lstrip("#"))]
        if other["stage"] == "rejected":
            out.append(f"after #{other['issue']}, which was rejected: edit AFTER in intake.md or reject this job")
        elif other["stage"] != "merged":
            out.append(f"after #{other['issue']} ({other['stage']})")
    return out + collisions(job, job["touches"], jobs)


def busy(jobs):
    return [j["id"] for j in jobs if j["stage"] in ACTIVE]


def replied_since_question(issue):
    """True when the author or operator commented after the factory's last comment."""
    last_factory = None
    replied = False
    for c in issue["comments"]:
        if c["body"].startswith(MARKER):
            last_factory, replied = c["createdAt"], False
        elif last_factory and c["author"]["login"] in {issue["author"]["login"], operator()}:
            replied = True
    return replied


# ---- Sync: fields derived from files ---------------------------------------


def sync(job):
    d = job_dir(job["id"])
    intake = d / "intake.md"
    if intake.exists():
        h = header(intake)
        job["intake"] = {"decision": h.get("DECISION"), "rescoped": h.get("RESCOPED") == "yes",
                         "risk": h.get("RISK"), "surfaces": listed(h.get("SURFACES"))}
        job["owner"] = h.get("OWNER")
    read_plan(job)
    if job["round"]:
        rd = round_dir(job)
        job["gate"] = header(rd / "checks.md").get("GATE") if (rd / "checks.md").exists() else None
        line = first_line(rd / "review.md")
        m = re.fullmatch(r"VERDICT:\s*(\w+)", line or "")
        job["review"] = None if line is None else m.group(1) if m and m.group(1) in VERDICTS else "invalid"
    job["cost_usd"] = cost_usd(job)
    return job


# ---- Transitions -----------------------------------------------------------


def escalate(job, why):
    """Write decision.md: why a human has to decide, and what."""
    (job_dir(job["id"]) / "decision.md").write_text(f"ESCALATE\n\n## Why\n{why}\n")


def pr_state(job):
    return gh_json("pr", "view", str(job["pr"]), "--json", "state")["state"]


def ready_pr(job):
    if gh_json("pr", "view", str(job["pr"]), "--json", "isDraft")["isDraft"]:
        gh("pr", "ready", str(job["pr"]))


def check_verdict(job, want):
    name = f"round-{job['round']}/review.md"
    require(job["review"] is not None, f"{name} doesn't exist")
    require(job["review"] != "invalid", f"the first line of {name} isn't VERDICT: APPROVE, CHANGES or ESCALATE")
    require(job["review"] in want, f"{name} says VERDICT: {job['review']}, not {' or '.join(want)}")


def check_round_left(job, stage):
    last = job["round"] >= job["round_limit"]
    require(last == (stage == "needs-human"),
            f"round {job['round']} of {job['round_limit']}: go to {'needs-human' if last else 'build'}")
    return last


def drop_worktree(job):
    if Path(tree_of(job)).exists():
        run(["git", "worktree", "remove", "--force", tree_of(job)])
        run(["git", "branch", "-D", branch_of(job)], check=False)


def next_round(job):
    job["round"] += 1
    round_dir(job).mkdir(exist_ok=True)
    job["gate"] = None
    job["review"] = None


def changed_files(job):
    return git(job, "-c", "core.quotepath=off", "diff", "--name-only", "--no-renames",
               f"origin/{BASE}...HEAD").stdout.splitlines()


def advance(job, stage):
    old = job["stage"]
    require(stage in TRANSITIONS.get(old, set()) or (stage == "merged" and old not in TERMINAL),
            f"{job['id']}: {old} → {stage} is not a legal transition")
    d = job_dir(job["id"])
    branch = branch_of(job)

    if stage == "merged":
        require(job["pr"] and pr_state(job) == "MERGED", "the PR isn't merged")
        if old == "needs-human":
            label("issue", job["issue"], remove=[LABELS["needs_human"]])

    elif stage == "rejected" and old in WAITING | {"planned"}:
        require((d / "rejection.md").exists(), "use `job reject` to reject this job")
        reason = (d / "rejection.md").read_text().split("\n", 1)[1].strip()
        comment("issue", job["issue"], f"### Factory: rejected\n\n{reason}")
        label("issue", job["issue"], remove=[LABELS["queue"], LABELS["needs_info"], LABELS["needs_human"]])
        if job["pr"]:
            gh("pr", "close", str(job["pr"]))
            run(["git", "push", "origin", "--delete", branch], check=False)

    elif old == "intake":
        want = {"needs-info": "NEEDS-INFO", "rejected": "REJECT", "planned": "ACCEPT"}[stage]
        decision = job["intake"] and job["intake"]["decision"]
        require(decision == want, f"intake.md says DECISION: {decision}, not {want}")
        title = f"### Factory intake: {decision}"
        if stage == "planned":
            i = job["intake"]
            require(job["owner"] in ROLES, f"intake.md says OWNER: {job['owner']}, not one of {', '.join(ROLES)}")
            require(i["risk"] in RISKS, f"intake.md says RISK: {i['risk']}, not low, medium or high")
            require(set(i["surfaces"]) <= SURFACES, "intake.md: SURFACES takes ui, security or none")
            check_plan(job, all_jobs())
            title += f" (owner {job['owner']}, risk {i['risk']}, surfaces: {', '.join(i['surfaces']) or 'none'})"
        body = (d / "intake.md").read_text().split("\n\n", 1)
        comment("issue", job["issue"], f"{title}\n\n{body[1].strip() if len(body) > 1 else ''}")
        if stage == "needs-info":
            label("issue", job["issue"], add=[LABELS["needs_info"]])
        elif stage == "rejected":
            label("issue", job["issue"], remove=[LABELS["queue"]])

    elif old == "needs-info":
        k = len(list(d.glob("intake-*.md"))) + 1
        (d / "intake.md").rename(d / f"intake-{k}.md")
        job["intake"] = None
        job["after"], job["touches"] = [], []
        write_issue_md(job)
        label("issue", job["issue"], remove=[LABELS["needs_info"]])

    elif old == "planned":  # → spec: the job starts
        plan_lock()
        jobs = all_jobs()
        held = blockers(job, jobs)
        require(not held, f"{job['id']} can't start yet: {'; '.join(held)}")
        require(len(busy(jobs)) < CONCURRENCY,
                f"concurrency {CONCURRENCY} reached; running: {', '.join(busy(jobs))}")
        write_issue_md(job)  # the user may have edited the issue while the job waited
        # Branch from the base as it is now, with everything this job waited for.
        fetch_base()
        WORKTREES.mkdir(exist_ok=True)
        run(["git", "worktree", "add", "-b", branch, tree_of(job), f"origin/{BASE}"])

    elif old == "spec":
        require((d / "spec.md").exists(), "spec.md doesn't exist")
        touches = listed(header(d / "spec.md").get("TOUCHES"))
        check_paths(touches, "spec.md")
        plan_lock()
        held = collisions(job, touches, all_jobs())
        if stage == "build":
            require(not held, f"another job holds paths this spec needs: {'; '.join(held)}. "
                              f"Run `factory/bin/job advance {job['id']} planned` and stop")
            next_round(job)
        else:
            require(held, "no other job holds the spec's paths: go to build")
            drop_worktree(job)
        job["touches"] = touches

    elif old == "build" and stage == "gate":
        status = first_line(d / "build.md")
        require(status == "STATUS: READY", f"build.md starts with {status!r}, not STATUS: READY")
        require(not git(job, "status", "--porcelain").stdout.strip(), "the worktree has uncommitted changes")
        require(int(git(job, "rev-list", "--count", f"origin/{BASE}..HEAD").stdout) > 0,
                f"{branch} has no commits on top of origin/{BASE}")
        git(job, "fetch", "origin", branch, check=False)
        head = commit_of(job)
        res = git(job, "rev-parse", f"origin/{branch}", check=False)
        remote = res.stdout.strip() if res.returncode == 0 else ""
        require(head == remote, f"{branch} isn't pushed: local {head[:7]}, origin {remote[:7] or 'missing'}")
        plan_lock()
        extra = [f for f in changed_files(job) if not any(covers(t, f) for t in job["touches"])]
        held = collisions(job, extra, all_jobs())
        require(not held, f"the branch changes files outside its TOUCHES that another job holds: {'; '.join(held)}. "
                          "Leave them out, or write STATUS: BLOCKED if the spec can't be met without them")
        job["touches"] += extra
        if not job["pr"]:
            prs = gh_json("pr", "list", "--head", branch, "--state", "open", "--json", "number,url")
            require(len(prs) == 1, f"expected one open PR from {branch}, found {len(prs)}")
            job["pr"], job["pr_url"] = prs[0]["number"], prs[0]["url"]

    elif old == "build":  # → needs-human
        status = first_line(d / "build.md")
        require(status == "STATUS: BLOCKED", f"build.md starts with {status!r}, not STATUS: BLOCKED")
        escalate(job, f"The {job['owner'] or 'engineer'} is blocked:\n\n"
                 + (section(d / "build.md", "Blocked") or "(no Blocked section)"))

    elif old == "gate":
        checks = round_dir(job) / "checks.md"
        require(checks.exists(), f"run the gate first: factory/bin/gate {job['id']}")
        h = header(checks)
        require(h.get("COMMIT") == commit_of(job),
                "checks.md was written for another commit; run the gate again")
        if stage == "review":
            require(h.get("GATE") == "PASS", "the gate didn't pass")
            require(not (round_dir(job) / "review.md").exists(), "this round already has a review.md")
        else:
            require(h.get("GATE") == "FAIL", "the gate passed")
            if check_round_left(job, stage):
                escalate(job, f"The gate failed in round {job['round']}, the last allowed round. "
                              f"See round-{job['round']}/checks.md.")
            else:
                next_round(job)

    elif old == "review":
        review = round_dir(job) / "review.md"
        if stage == "merging":
            check_verdict(job, {"APPROVE"})
            require(header(round_dir(job) / "checks.md").get("COMMIT") == commit_of(job),
                    "the branch has commits the gate and the verifier haven't seen")
        elif stage == "needs-human" and job["review"] == "ESCALATE":
            escalate(job, section(review, "For the human") or review.read_text().split("\n", 1)[1].strip())
        else:
            check_verdict(job, {"CHANGES"})
            if check_round_left(job, stage):
                escalate(job, f"Rounds exhausted, and the verifier still wants changes in round {job['round']}:\n\n"
                              + (section(review, "Findings") or "(no Findings section)"))
            else:
                next_round(job)

    elif old == "needs-human":
        feedback = [p.stat().st_mtime for p in d.glob("feedback-*.md")]
        require(feedback and max(feedback) > (d / "decision.md").stat().st_mtime,
                "use `job feedback` to send a job back to its owner")
        job["round_limit"] = job["round"] + CONFIG["max_rounds"]
        next_round(job)
        label("issue", job["issue"], remove=[LABELS["needs_human"]])

    if stage == "needs-human":
        body = f"### Factory: needs a human\n\n{(d / 'decision.md').read_text().split(chr(10), 1)[1].strip()}"
        if job["pr"]:
            ready_pr(job)
            comment("pr", job["pr"], body)
        else:
            comment("issue", job["issue"], body)
        label("issue", job["issue"], add=[LABELS["needs_human"]])

    if stage in TERMINAL:
        drop_worktree(job)

    job["stage"] = stage
    job["ended"] = now() if stage in TERMINAL | WAITING else None
    return job


# ---- The queue -------------------------------------------------------------


def rows(issues, jobs):
    """Lines of the queue, in the order to act on them. Two `start` lines never
    collide: each is checked against the running jobs and the `start` lines above it."""
    by_issue = {j["issue"]: j for j in jobs}
    resume, triage, planned, other = [], [], [], []
    for n in sorted(issues):
        j = by_issue.get(n)
        if not j:
            triage.append(("triage", n, "-", "-", issues[n]["title"]))
            continue
        line = lambda action, note: (action, n, j["id"], j["stage"], note)
        if j["stage"] == "intake":
            triage.append(line("triage", j["title"]))
        elif j["stage"] == "planned":
            planned.append(j)
        elif j["stage"] == "needs-info":
            if replied_since_question(fetch_issue(n)):
                triage.append(line("triage", "author replied"))
            else:
                other.append(line("wait", "waiting for the author"))
        elif j["stage"] == "needs-human":
            other.append(line("wait", f"merge PR #{j['pr']}, or give feedback" if j["pr"] else "give feedback"))
        elif j["stage"] == "rejected":
            other.append(line("skip", f"rejected; delete factory/jobs/{j['id']} to retry"))
        elif j["stage"] == "merged":
            other.append(line("skip", "merged"))
        else:
            resume.append(line("resume", f"{j['owner'] or 'engineer'}, round {j['round']}"))
    for j in jobs:
        if j["issue"] not in issues and j["stage"] not in TERMINAL | WAITING:
            other.append(("skip", j["issue"], j["id"], j["stage"],
                          f"issue is closed or no longer labeled {LABELS['queue']}"))
    start, hold = [], []
    for j in planned:
        held = blockers(j, jobs)
        if not held and len(busy(jobs)) >= CONCURRENCY:
            held = [f"concurrency {CONCURRENCY} reached"]
        if held:
            hold.append(("hold", j["issue"], j["id"], "planned", "; ".join(held)))
        else:
            start.append(("start", j["issue"], j["id"], "planned",
                          f"{j['owner'] or 'engineer'}, touches {', '.join(j['touches'])}"))
            j["stage"] = "spec"  # in this snapshot only, so later lines see it running
    return resume + triage + start + hold + other


# ---- Merge and feedback ----------------------------------------------------


def wait_for_merge(job):
    """The PR's state once GitHub is done with it. With a merge queue, `gh pr merge` only
    puts the PR in line and returns."""
    end = time.monotonic() + MERGE_WAIT
    while True:
        try:
            state = pr_state(job)
        except Refused:
            state = "OPEN"  # a dropped connection says nothing about the PR
        if state != "OPEN" or time.monotonic() > end:
            return state
        time.sleep(min(10, CONFIG["watch_seconds"]))


def merge(job):
    # One merge at a time: each one is gated on top of the merge before it.
    lock(JOBS / ".merge.lock")
    sync(job)
    if job["stage"] == "review":
        save(advance(job, "merging"))
    require(job["stage"] == "merging", f"{job['id']} is in {job['stage']}, not review or merging")
    if job["pr"] and pr_state(job) == "MERGED":
        save(advance(sync(job), "merged"))
        return f"{job['id']}: merged PR #{job['pr']}"

    def fail(why):
        escalate(job, why)
        save(advance(sync(job), "needs-human"))
        return f"{job['id']}: needs-human: {why.splitlines()[0]}"

    fetch_base()
    if bootstrapping() and CHECKS in changed_files(job):
        return fail(f"This PR sets up `{CHECKS}`, the checks every later PR is judged by, so the factory doesn't merge "
                    "it by itself. Read that file, try the project, and merge the PR.")
    merged = git(job, "merge", "--no-edit", f"origin/{BASE}", check=False)
    if merged.returncode != 0:
        git(job, "merge", "--abort", check=False)
        return fail(f"The branch conflicts with {BASE}:\n\n```\n{merged.stdout.strip()}\n```")
    gate = subprocess.run([str(BIN / "gate"), job["id"], "--merge"], capture_output=True, text=True)
    if gate.returncode != 0:
        return fail(f"The gate failed after syncing with {BASE}. "
                    f"See round-{job['round']}/merge-checks.md.\n\n{(gate.stdout + gate.stderr).strip()}")
    try:
        git(job, "push", "origin", branch_of(job))
        ready_pr(job)
        gh("pr", "merge", str(job["pr"]), f"--{CONFIG['merge_method']}")
    except Refused as e:
        return fail(f"The merge failed:\n\n```\n{e}\n```")
    # Only now: deleting the branch of a PR that is still open closes it.
    state = wait_for_merge(job)
    if state != "MERGED":
        return fail(f"GitHub accepted the merge, but the PR is {state.lower()} and not merged"
                    + (f" after {MERGE_WAIT // 60} minutes" if state == "OPEN" else "")
                    + ". A merge queue or a required check may be holding it: look at the PR.")
    # GitHub may already have deleted the branch on merge.
    run(["git", "push", "origin", "--delete", branch_of(job)], check=False)
    save(advance(sync(job), "merged"))
    return f"{job['id']}: merged PR #{job['pr']}"


def feedback(job, text):
    require(job["stage"] == "needs-human", f"{job['id']} is in {job['stage']}, not needs-human")
    d = job_dir(job["id"])
    k = len(list(d.glob("feedback-*.md"))) + 1
    (d / f"feedback-{k}.md").write_text(
        f"# Feedback {k}\n\nFrom @{operator()} after the job escalated.\n\n{text.strip()}\n")
    save(advance(sync(job), "build"))
    return f"{job['id']}: feedback-{k}.md, round {job['round']}"
