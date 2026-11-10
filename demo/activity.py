#!/usr/bin/env python3
"""Six weeks of two people's planners, made through the API by each of them.

Run by /opt/ops/bin/app-deploy after a fresh database and before the
snapshot the hourly reset restores:

    python3 demo/activity.py http://127.0.0.1:<port>

Karim Rahimi (admin) is a software developer who also teaches and builds
his own products - the busy planner: areas under each pillar, projects in
every state, five weekly targets with six weeks of history, tasks due and
completed across those weeks (some late, some linked to targets), recurring
tasks, notes and five written weekly reviews. This week's review is left
for the visitor to write.

Sara Ahmadi (sara) is a designer with a small planner of her own - there to
show that each person sees only their own: sign in as either and the other
is not there.

Everything goes through the API as its owner. A task completed in the past
is moved to completed (which stamps now) and then given the day it was
really completed. Dates are relative to today; weeks start on Saturday.
Deterministic: a fixed seed.
"""
import datetime as dt
import json
import os
import random
import sys
import urllib.error
import urllib.request

import yaml

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:4104").rstrip("/") + "/api"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
rng = random.Random(20261110)
today = dt.date.today()

sessions = {}
current = {"who": "admin"}
seeded = {r["username"]: r["password"] for r in yaml.safe_load(open(os.path.join(ROOT, "app.yaml")))["auth"]["seed"]}


def as_(who):
    """Act as `who` from here on, signing in the first time."""
    current["who"] = who
    if who not in sessions:
        sessions[who] = {}
        call("POST", "/auth/login", {"username": who, "password": seeded[who]})


def call(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json", "X-Requested-With": "fetch"}
    session = sessions.setdefault(current["who"], {})
    if session:
        headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in session.items())
    req = urllib.request.Request(BASE + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            for c in r.headers.get_all("Set-Cookie") or []:
                k, v = c.split(";", 1)[0].split("=", 1)
                session[k.strip()] = v
            raw = r.read()
            return json.loads(raw) if raw else None
    except urllib.error.HTTPError as e:
        raise SystemExit(f"{current['who']}: {method} {path} -> {e.code}: {e.read().decode()[:400]}\n{json.dumps(body)[:600]}")


def rows(path):
    return call("GET", f"{path}{'&' if '?' in path else '?'}per_page=200")["data"]


def create(path, body):
    return call("POST", path, body)


def put(path, rid, body):
    return call("PUT", f"{path}/{rid}", body)


def iso(d):
    return d.isoformat()


def saturday(d):
    return d - dt.timedelta(days=(d - dt.date(2000, 1, 1)).days % 7)


THIS_WEEK = saturday(today)


def complete(task_id, on):
    """Completed on a past day: completed now, then dated as it really was."""
    put("/tasks", task_id, {"status": "completed"})
    if on != today:
        at = f"{iso(on)} {rng.randint(8, 21):02d}:{rng.choice([5, 12, 20, 34, 41, 55]):02d}:00"
        put("/tasks", task_id, {"completed_on": iso(on), "completed_at": at})


# ============================================================== Karim
as_("admin")
pillars = {p["name"]: p["id"] for p in rows("/pillars")}

AREAS = {
    "Health": ["Sleep", "Exercise and MMA", "Nutrition", "Well-being", "Family time"],
    "Career": ["LinkedIn", "GitHub", "CV and portfolio", "Remote job applications", "Networking", "Freelance"],
    "Reputation": ["Studio", "Teaching content", "Video production", "Personal brand", "Publishing"],
    "Knowledge": ["AI engineering", "LLMs and RAG", "Automation", "Software architecture", "Books and courses"],
    "Production": ["Pharmacy system", "Accounting project", "Invoice app", "Code generator", "Property app", "Client work"],
}
areas = {}
for pillar, names in AREAS.items():
    for name in names:
        areas[name] = create("/areas", {"pillar_id": pillars[pillar], "name": name})["id"]

# --- projects ------------------------------------------------------------
PROJECTS = [
    # name, pillar, area, status, priority, start (days ago), deadline (days ahead), next action, description
    ("Pharmacy system 2.0", "Production", "Pharmacy system", "in_progress", "high", 40, 24,
     "Finish the stock-transfer screen", "Multi-branch stock, new reports and a faster till."),
    ("Invoice app - first paying client", "Production", "Invoice app", "in_progress", "urgent", 21, 9,
     "Send the client the demo link", "Set up, import their customers, train two people."),
    ("Code generator docs site", "Production", "Code generator", "planned", "medium", None, 45,
     "Outline the first five pages", "A public site with the reference and three tutorials."),
    ("AI agents course (8 lessons)", "Reputation", "Teaching content", "in_progress", "high", 30, 30,
     "Record lesson 4: tools", "Eight short lessons with code, published weekly."),
    ("Studio channel relaunch", "Reputation", "Studio", "on_hold", "medium", 50, None,
     "Wait for the new microphone", "New intro, thumbnails and a steady upload day."),
    ("Remote job search Q4", "Career", "Remote job applications", "in_progress", "high", 35, 50,
     "Apply to the two saved roles", "Ten good applications a month, each with a tailored CV."),
    ("Portfolio website", "Career", "CV and portfolio", "completed", "medium", 60, -20,
     None, "Case studies of three products, contact form."),
    ("RAG over the clinic documents", "Knowledge", "LLMs and RAG", "backlog", "low", None, None,
     None, "A weekend experiment: question answering over PDFs."),
]
projects = {}
for name, pillar, area, status, prio, start, deadline, nxt, desc in PROJECTS:
    body = {"name": name, "pillar_id": pillars[pillar], "area_id": areas[area], "status": "planned",
            "priority": prio, "description": desc}
    if start is not None:
        body["start_date"] = iso(today - dt.timedelta(days=start))
    if deadline is not None:
        body["deadline"] = iso(today + dt.timedelta(days=deadline))
    if nxt:
        body["next_action"] = nxt
    p = create("/projects", body)
    projects[name] = p["id"]
    if status != "planned":
        put("/projects", p["id"], {"status": status})
    if status == "completed":
        put("/projects", p["id"], {"completed_on": iso(today - dt.timedelta(days=20))})

# --- weekly targets, with six weeks behind them ---------------------------
TARGETS = [
    # name, pillar, per week, unit, how well it went: share done in past weeks
    ("Workouts", "Health", 3, "workouts", [3, 2, 3, 3, 1, 2]),
    ("Job applications", "Career", 3, "applications", [2, 3, 1, 3, 2, 3]),
    ("Publications", "Reputation", 2, "publications", [1, 2, 2, 0, 1, 2]),
    ("Study sessions", "Knowledge", 3, "sessions", [3, 3, 2, 3, 3, 1]),
    ("Focused dev sessions", "Production", 4, "sessions", [4, 3, 5, 4, 2, 4]),
]
targets = {}
for name, pillar, qty, unit, history in TARGETS:
    t = create("/targets", {"name": name, "pillar_id": pillars[pillar], "quantity": qty, "unit": unit})
    targets[name] = t["id"]
    for k, done in enumerate(history, start=1):
        create("/target_weeks", {"target_id": t["id"], "pillar_id": pillars[pillar], "name": name, "unit": unit,
                                 "quantity": qty, "week_start": iso(THIS_WEEK - dt.timedelta(days=7 * k)), "done": done})

# --- tasks across the six weeks behind and this week -----------------------
TASK_POOL = [
    # title, area, project, target
    ("Gym: strength session", "Exercise and MMA", None, "Workouts"),
    ("MMA class", "Exercise and MMA", None, "Workouts"),
    ("In bed by 23:00 all week", "Sleep", None, None),
    ("Cook for the week", "Nutrition", None, None),
    ("Call parents", "Family time", None, None),
    ("Apply: backend engineer (remote)", "Remote job applications", "Remote job search Q4", "Job applications"),
    ("Apply: full-stack role in Berlin (remote)", "Remote job applications", "Remote job search Q4", "Job applications"),
    ("Tailor CV for product roles", "CV and portfolio", "Remote job search Q4", None),
    ("Post on LinkedIn about the code generator", "LinkedIn", None, "Publications"),
    ("Write 3 helpful GitHub issues/PRs", "GitHub", None, None),
    ("Coffee chat with a former colleague", "Networking", None, None),
    ("Record lesson: prompts and tools", "Teaching content", "AI agents course (8 lessons)", "Publications"),
    ("Edit and publish lesson video", "Video production", "AI agents course (8 lessons)", "Publications"),
    ("Read 2 chapters: Designing Data-Intensive Applications", "Books and courses", None, "Study sessions"),
    ("Course: evaluation of LLM apps", "AI engineering", None, "Study sessions"),
    ("Build a small RAG demo", "LLMs and RAG", None, "Study sessions"),
    ("n8n: automate the weekly report", "Automation", None, None),
    ("Pharmacy: stock transfer API", "Pharmacy system", "Pharmacy system 2.0", "Focused dev sessions"),
    ("Pharmacy: branch report", "Pharmacy system", "Pharmacy system 2.0", "Focused dev sessions"),
    ("Pharmacy: fix rounding on returns", "Pharmacy system", "Pharmacy system 2.0", None),
    ("Invoice app: import client's customers", "Invoice app", "Invoice app - first paying client", "Focused dev sessions"),
    ("Invoice app: PDF layout for the client", "Invoice app", "Invoice app - first paying client", "Focused dev sessions"),
    ("Accounting project: year-end report", "Accounting project", None, "Focused dev sessions"),
    ("Code generator: release notes", "Code generator", None, None),
    ("Client call: property app changes", "Client work", None, None),
]
PRIORITIES = ["low", "medium", "medium", "medium", "high", "high", "urgent"]
ESTIMATES = ["m30", "h1", "h1", "h2", "h2", "h4", None]


def new_task(title, area, project, target, due, priority=None, estimate="pick", notes=None):
    body = {"title": title, "area_id": areas[area], "due_date": iso(due) if due else None,
            "priority": priority or rng.choice(PRIORITIES)}
    if project:
        body["project_id"] = projects[project]
    if target:
        body["target_id"] = targets[target]
    est = rng.choice(ESTIMATES) if estimate == "pick" else estimate
    if est:
        body["estimate"] = est
    if notes:
        body["notes"] = notes
    return create("/tasks", body)


# Past weeks: 12-16 tasks each, most completed on or near their day,
# a few cancelled, a few still open (overdue now).
for k in range(6, 0, -1):
    week = THIS_WEEK - dt.timedelta(days=7 * k)
    picks = rng.sample(TASK_POOL, rng.randint(12, 16))
    for title, area, project, target in picks:
        due = week + dt.timedelta(days=rng.randint(0, 6))
        t = new_task(title, area, project, target, due)
        roll = rng.random()
        if roll < 0.80:
            on = min(due + dt.timedelta(days=rng.choice([0, 0, 0, 1, -1, 2])), today)
            on = max(on, week)
            complete(t["id"], on)
        elif roll < 0.88:
            put("/tasks", t["id"], {"status": "cancelled"})
        elif k > 2:
            # Old and unfinished: let it go.
            put("/tasks", t["id"], {"status": "cancelled"})
        # else: left open - overdue now

# This week: days gone by mostly done, today half done, the rest ahead.
picks = rng.sample(TASK_POOL, 12)
days_in = (today - THIS_WEEK).days
for i, (title, area, project, target) in enumerate(picks):
    due = THIS_WEEK + dt.timedelta(days=i % 7)
    t = new_task(title, area, project, target, due)
    if due < today and rng.random() < 0.8:
        complete(t["id"], due)
    elif due == today and i % 2 == 0:
        complete(t["id"], today)

# Today, for certain: something to tick on Home.
for title, area, project, target, prio in [
    ("Pharmacy: review the stock-transfer screen", "Pharmacy system", "Pharmacy system 2.0", "Focused dev sessions", "high"),
    ("Send the invoice-app demo link to the client", "Invoice app", "Invoice app - first paying client", None, "urgent"),
    ("Gym: conditioning", "Exercise and MMA", None, "Workouts", "medium"),
    ("Reply to the recruiter", "Remote job applications", "Remote job search Q4", None, "high"),
]:
    new_task(title, area, project, target, today, priority=prio)
done_today = new_task("Morning: plan the day (10 min)", "Well-being", None, None, today, priority="low", estimate="m15")
complete(done_today["id"], today)

# Coming up, and a few without a date.
for d, title, area, project, target in [
    (1, "Record lesson 4: tools", "Teaching content", "AI agents course (8 lessons)", "Publications"),
    (2, "Apply: platform engineer (remote)", "Remote job applications", "Remote job search Q4", "Job applications"),
    (3, "Invoice app: training session", "Invoice app", "Invoice app - first paying client", None),
    (5, "Pharmacy: branch report", "Pharmacy system", "Pharmacy system 2.0", "Focused dev sessions"),
    (6, "Long run + stretching", "Exercise and MMA", None, "Workouts"),
    (9, "Code generator docs: outline", "Code generator", "Code generator docs site", None),
]:
    new_task(title, area, project, target, today + dt.timedelta(days=d))
for title, area in [("Try a new thumbnail style", "Studio"), ("Read about agent evaluation", "AI engineering"),
                    ("Clean up old GitHub repos", "GitHub")]:
    new_task(title, area, None, None, None, priority="low", estimate=None)

# --- recurring tasks -------------------------------------------------------
create("/task_templates", {"title": "Plan tomorrow (10 min)", "every": "workdays", "pillar_id": pillars["Health"],
                           "area_id": areas["Well-being"], "priority": "low", "estimate": "m15",
                           "next_date": iso(today + dt.timedelta(days=1))})
create("/task_templates", {"title": "Weekly review", "every": "weekly", "pillar_id": pillars["Knowledge"],
                           "priority": "high", "estimate": "m30",
                           "next_date": iso(THIS_WEEK + dt.timedelta(days=6))})
create("/task_templates", {"title": "Newsletter to students", "every": "monthly", "pillar_id": pillars["Reputation"],
                           "area_id": areas["Publishing"], "target_id": targets["Publications"], "priority": "medium",
                           "estimate": "h2", "next_date": iso(today + dt.timedelta(days=12))})

# --- this week's +1s (done without a task) --------------------------------
for tw in rows("/target_weeks?f[is_current]=true"):
    plus = {"Workouts": 1, "Study sessions": 1, "Focused dev sessions": 1}.get(tw["name"], 0)
    if plus:
        put("/target_weeks", tw["id"], {"done": plus})

# --- notes ---------------------------------------------------------------
for title, body, pillar, project, pinned in [
    ("Weekly rules", "1. Plan tomorrow before closing the laptop.\n2. Deep work before messages.\n3. Three workouts are not negotiable.", None, None, True),
    ("Course outline", "1 Prompts  2 Tools  3 Memory  4 RAG  5 Evaluation  6 Agents  7 Deploying  8 Costs", "Reputation", "AI agents course (8 lessons)", True),
    ("Client: invoice app wishes", "Their own logo, two currencies, a monthly statement per customer.", "Production", "Invoice app - first paying client", False),
    ("Interview questions to prepare", "System design: a URL shortener; a rate limiter. Behavioural: a project that failed.", "Career", "Remote job search Q4", False),
    ("Book: Deep Work", "Schedule every minute; quit social media for 30 days; embrace boredom.", "Knowledge", None, False),
    ("Ideas for videos", "Code generator in 10 minutes; my weekly review; a VPS for 5 dollars.", "Reputation", None, False),
]:
    body_ = {"title": title, "body": body, "pinned": pinned}
    if pillar:
        body_["pillar_id"] = pillars[pillar]
    if project:
        body_["project_id"] = projects[project]
    create("/notes", body_)

# --- five weekly reviews behind ---------------------------------------------
REVIEWS = [
    ("Shipped the pharmacy branch screen and two lessons.", "Only one publication; the video edit took two evenings.",
     "Client messages in the middle of deep work.", "Batch the edits: record two lessons in one sitting.",
     "Messages only at 12:00 and 17:00.", "1. Invoice app import\n2. Lesson 3\n3. Three workouts"),
    ("All four dev sessions, three study sessions.", "Two job applications instead of three.",
     "A long debugging session on rounding.", "Write the failing test first - it found the bug in ten minutes.",
     "Apply on Saturday morning, before anything else.", "1. Applications\n2. Pharmacy reports\n3. Sleep before 23:00"),
    ("Portfolio cleaned up, three applications sent.", "No publications this week.",
     "A family event took the weekend - and that was right.", "Plan publications for weekdays, not weekends.",
     "Schedule the post on Wednesday.", "1. One LinkedIn post\n2. Course lesson 2\n3. Invoice app demo"),
    ("Good training week, the course outline is done.", "Pharmacy work slipped to next week.",
     "Too many small client requests.", "Small requests need a fixed slot.",
     "Client work Tuesday and Thursday afternoons only.", "1. Pharmacy transfer API\n2. Two applications\n3. Study RAG"),
    ("Invoice app contract signed.", "Only one workout - knee pain.",
     "Worry about the knee.", "Rest is part of training.",
     "See a physio; swap MMA for swimming this week.", "1. Physio\n2. Contract kick-off\n3. Lesson 1"),
]
for k, (acc, missed, dis, learned, improve, prio) in enumerate(REVIEWS, start=1):
    create("/weekly_reviews", {"week_start": iso(THIS_WEEK - dt.timedelta(days=7 * k) + dt.timedelta(days=6)),
                               "accomplished": acc, "missed": missed, "distraction": dis, "learned": learned,
                               "improve": improve, "priorities": prio})

# ============================================================== Sara
as_("sara")
sp = {p["name"]: p["id"] for p in rows("/pillars")}
put("/pillars", sp["Production"], {"name": "Studio work", "description": "Client design projects"})
put("/pillars", sp["Reputation"], {"archived": True})
sp["Studio work"] = sp.pop("Production")
sproj = create("/projects", {"name": "Bakery brand identity", "pillar_id": sp["Studio work"], "status": "planned",
                             "priority": "high", "next_action": "Three logo sketches",
                             "deadline": iso(today + dt.timedelta(days=14))})
put("/projects", sproj["id"], {"status": "in_progress"})
st = create("/targets", {"name": "Drawing practice", "pillar_id": sp["Knowledge"], "quantity": 5, "unit": "sessions"})
create("/targets", {"name": "Swimming", "pillar_id": sp["Health"], "quantity": 2, "unit": "workouts"})
for d, title, pillar, project, target, done in [
    (-2, "Logo sketches - round 1", "Studio work", sproj["id"], None, True),
    (-1, "Figure drawing, 30 min", "Knowledge", None, st["id"], True),
    (0, "Figure drawing, 30 min", "Knowledge", None, st["id"], False),
    (0, "Send the bakery a mood board", "Studio work", sproj["id"], None, False),
    (2, "Update Behance with two projects", "Career", None, None, False),
]:
    body = {"title": title, "pillar_id": sp[pillar], "due_date": iso(today + dt.timedelta(days=d))}
    if project:
        body["project_id"] = project
    if target:
        body["target_id"] = target
    t = create("/tasks", body)
    if done:
        complete(t["id"], max(today + dt.timedelta(days=d), THIS_WEEK))
create("/notes", {"title": "Colour ideas for the bakery", "body": "Warm cream, dark chocolate, one bright cherry accent.",
                  "pillar_id": sp["Studio work"], "project_id": sproj["id"], "pinned": True})

as_("admin")
print("activity: Karim -", len(rows("/tasks")), "tasks,", len(rows("/target_weeks")), "target weeks,",
      len(rows("/weekly_reviews")), "reviews; Sara has her own")
