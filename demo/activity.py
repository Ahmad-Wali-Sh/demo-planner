#!/usr/bin/env python3
"""Six weeks of a small team's goals and tasks, made through the API by the team.

Run by /opt/ops/bin/app-deploy after a fresh database and before the
snapshot the hourly reset restores:

    python3 demo/activity.py http://127.0.0.1:<port>

The schema seeds only the categories and the logins. Here the team ("Noor
Digital": Ahmad the owner, Laila the manager, Sara and Omid) sets its goals
and breaks each into sized tasks. Tasks whose day has passed are finished by
whoever they belong to, a few are left late, today's are partly done, and
the rest wait - so My day, the board, the calendar, every goal's progress
and every report have something true to show.

Every write goes through the API as the right person. A task finished in
the past is moved to Done (which stamps today) and then given the day it
was really finished, the way somebody catching up on Friday would.

Dates are relative to today, and the hourly reset shifts them forward, so
"today" stays today. Deterministic: a fixed seed.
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
rng = random.Random(20261010)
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
    headers = {"Content-Type": "application/json"}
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


def move(path, rid, to):
    return call("POST", f"{path}/{rid}/transition", {"to": to})


def amend(path, rid, **values):
    """Change a few fields of a saved record, the way its form does."""
    record = call("GET", f"{path}/{rid}")
    return call("PUT", f"{path}/{rid}", {**record, **values})


def day(offset):
    """Today plus `offset` days (negative = in the past)."""
    return (today + dt.timedelta(days=offset)).isoformat()


# ---- who is who ---------------------------------------------------------------------
as_("admin")
users = {u["username"]: u["id"] for u in rows("/users")}
cats = {c["name"]: c["id"] for c in rows("/categories")}
A, L, S, O = "admin", "manager", "sara", "omid"   # Ahmad, Laila, Sara, Omid

# A task: (title, size, who, due, state)
#   due    days from today
#   state  ""        by its date: finished if the day has passed, waiting if not
#          "late"    its day has passed and it is still open
#          "doing"   in progress
#          "done"    finished today (or on its day, if that has passed)
#          "cancel"  will not be done
#
# A goal: (title, category, owner, priority, started, target, end, why, tasks)
#   end    "" running | "planned" | "achieved:<days>" | "dropped"
GOALS = [
    ("Launch the new company website", "Product", L, "high", -40, 12, "",
     "The old site does not say what we do. The new one has to bring enquiries, in two languages, and load fast on a phone.", [
        ("Write the brief and agree the pages", 2, L, -38, ""),
        ("Collect texts from every department", 2, S, -33, ""),
        ("Design the home page", 3, S, -27, ""),
        ("Design the product and contact pages", 3, S, -21, ""),
        ("Build the page templates", 5, O, -14, ""),
        ("Set up hosting and the domain", 1, O, -12, ""),
        ("Translate the texts to Dari", 3, S, -6, ""),
        ("Connect the contact form to the mailbox", 2, O, -3, ""),
        ("Take new photos of the team", 2, S, -2, "late"),
        ("Fix the menu on small phones", 2, O, 0, "doing"),
        ("Write the About us page", 2, S, 0, ""),
        ("Check every page for spelling", 1, L, 0, ""),
        ("Speed test and image compression", 2, O, 2, ""),
        ("Set up visitor statistics", 1, O, 4, ""),
        ("Show the site to three customers", 2, L, 6, ""),
        ("Redirect the old addresses", 1, O, 9, ""),
        ("Go live and announce", 2, L, 12, ""),
     ]),
    ("Release the mobile app 2.0", "Product", O, "high", -30, 35, "",
     "Customers ask for the app to work without internet and to send reminders. Version 2.0 is those two things, done well.", [
        ("List what 2.0 must and must not do", 2, O, -28, ""),
        ("Design the new home screen", 3, S, -22, ""),
        ("Offline storage for orders", 5, O, -12, ""),
        ("Sync when the connection comes back", 5, O, -1, "late"),
        ("Reminder notifications", 3, O, 0, "doing"),
        ("Review the offline screens with Laila", 1, O, 0, ""),
        ("Dark mode", 2, O, 5, ""),
        ("Test on five old phones", 3, S, 9, ""),
        ("Fix what the testers find", 3, O, 16, ""),
        ("Write the release notes", 1, S, 22, ""),
        ("Screenshots for the app stores", 2, S, 24, ""),
        ("Publish to the stores", 2, O, 33, ""),
        ("Fingerprint sign-in", 3, O, 20, "cancel"),
     ]),
    ("Reach 500 paying customers", "Customers", A, "high", -45, 60, "",
     "We are at 380. Five hundred pays for the two new developers and the Mazar office.", [
        ("Count where today's customers came from", 2, L, -42, ""),
        ("Call 40 customers who stopped paying", 3, S, -30, ""),
        ("Offer a yearly plan with two months free", 2, A, -24, ""),
        ("Visit ten pharmacies in Herat", 3, L, -15, ""),
        ("Write the referral offer", 1, S, -9, ""),
        ("Train two resellers in Kabul", 3, L, -4, ""),
        ("Follow up the Kabul pharmacy leads", 2, L, 0, ""),
        ("Send the yearly-plan offer to the trial users", 1, S, 0, "done"),
        ("Agree prices with the Kandahar reseller", 2, A, 1, ""),
        ("Stand at the Herat trade fair", 3, L, 14, ""),
        ("Review the numbers at 450", 1, A, 30, ""),
        ("Ask the 20 happiest customers for a referral", 2, S, 7, ""),
     ]),
    ("Answer every support request within 4 hours", "Customers", S, "normal", -25, 20, "",
     "Slow answers are the first reason customers give for leaving. Four working hours, measured every week.", [
        ("Measure today's reply time", 1, S, -23, ""),
        ("Write answers to the 20 commonest questions", 3, S, -16, ""),
        ("Put the answers in the app's help page", 2, O, -10, ""),
        ("Agree who answers on which day", 1, L, -8, ""),
        ("Set up one shared support inbox", 2, O, -5, ""),
        ("Answer yesterday's open requests", 1, S, 0, "done"),
        ("Report last week's reply times", 1, S, 0, ""),
        ("Record three short how-to videos", 3, S, 6, ""),
        ("Add a 'was this useful' button", 2, O, 11, ""),
        ("Review after one month", 1, L, 19, ""),
     ]),
    ("Publish 12 customer stories", "Marketing", S, "normal", -35, -3, "",
     "A pharmacy owner believes another pharmacy owner. Twelve short stories, one a week.", [
        ("Pick twelve customers and ask them", 2, S, -33, ""),
        ("Write the interview questions", 1, S, -31, ""),
        ("Stories 1 to 3", 3, S, -24, ""),
        ("Stories 4 to 6", 3, S, -17, ""),
        ("Stories 7 to 9", 3, S, -10, ""),
        ("Stories 10 to 12", 3, S, -4, "late"),
        ("Photos for the last three stories", 1, S, -3, "late"),
        ("Put the stories on the new website", 2, O, 3, ""),
     ]),
    ("Grow the newsletter to 5,000 readers", "Marketing", S, "low", -20, 45, "",
     "The newsletter is the one channel we own. 2,100 readers today.", [
        ("Clean the list of dead addresses", 1, S, -18, ""),
        ("Add a sign-up box to the website", 1, O, -8, ""),
        ("Plan eight issues", 2, S, -5, ""),
        ("Write this month's issue", 2, S, 1, ""),
        ("Offer the price guide for signing up", 2, S, 8, ""),
        ("Ask resellers to forward it", 1, L, 15, ""),
        ("Try one paid promotion", 2, S, 25, ""),
        ("Count readers and decide what to keep", 1, S, 44, ""),
     ]),
    ("Hire two developers", "Team", L, "high", -42, 10, "",
     "Omid cannot build the app and keep the servers running. Two developers before the end of the quarter.", [
        ("Write the job description", 1, L, -40, ""),
        ("Post the job in three places", 1, L, -37, ""),
        ("Read the applications", 2, L, -27, ""),
        ("Prepare the practical test", 2, O, -25, ""),
        ("First interviews", 3, L, -18, ""),
        ("Mark the practical tests", 3, O, -11, ""),
        ("Second interviews", 3, A, -5, ""),
        ("Check references", 1, L, -1, "late"),
        ("Make the two offers", 2, A, 0, ""),
        ("Prepare desks, laptops and accounts", 2, O, 5, ""),
        ("Plan their first two weeks", 2, O, 8, ""),
     ]),
    ("Finish the team's English course", "Team", L, "normal", -44, -10, "achieved:-9",
     "Half our customers' paperwork is in English. Everybody passes level B1.", [
        ("Choose the course and the teacher", 1, L, -43, ""),
        ("Agree the class times", 1, L, -41, ""),
        ("Weeks 1 and 2", 2, S, -30, ""),
        ("Weeks 3 and 4", 2, O, -16, ""),
        ("Final test", 2, L, -11, ""),
        ("Extra speaking class", 1, S, -14, "cancel"),
     ]),
    ("Close the yearly accounts", "Finance", A, "high", -38, -6, "achieved:-7",
     "Closed and filed before the deadline, without the last-week rush of last year.", [
        ("Collect every missing receipt", 2, L, -34, ""),
        ("Reconcile the bank accounts", 3, A, -27, ""),
        ("Count the equipment", 1, O, -22, ""),
        ("Review with the accountant", 2, A, -14, ""),
        ("File the tax return", 2, A, -8, ""),
     ]),
    ("Move invoicing to the new system", "Finance", A, "normal", -15, 30, "",
     "Invoices are typed by hand in a spreadsheet. The new system numbers them, prints them and shows who has not paid.", [
        ("List what an invoice must show", 1, A, -13, ""),
        ("Bring the customer list across", 2, O, -7, ""),
        ("Design the printed invoice", 2, S, -2, ""),
        ("Enter the unpaid invoices", 2, L, 0, "doing"),
        ("Check ten invoices against the spreadsheet", 1, A, 0, ""),
        ("Train Laila and Sara", 1, A, 6, ""),
        ("Run both systems side by side for two weeks", 3, L, 18, ""),
        ("Switch off the spreadsheet", 1, A, 29, ""),
     ]),
    ("Open the Mazar-i-Sharif office", "Team", A, "normal", 0, 90, "planned",
     "A third of new customers are in the north. One room, two people, by the spring.", [
        ("Decide the budget", 2, A, 10, ""),
        ("Find three possible rooms", 2, L, 20, ""),
        ("Register the branch", 3, A, 35, ""),
        ("Hire the office lead", 3, L, 50, ""),
        ("Internet, desks and a signboard", 2, O, 70, ""),
     ]),
    ("Run a 10 km race", "Personal", O, "low", -30, 25, "",
     "From the desk to ten kilometres without stopping.", [
        ("Buy running shoes", 1, O, -29, ""),
        ("Run 3 km three times a week", 2, O, -18, ""),
        ("Run 5 km without stopping", 3, O, -6, ""),
        ("Today's 6 km run", 1, O, 0, ""),
        ("Run 8 km", 3, O, 10, ""),
        ("Sign up for the race", 1, O, 3, ""),
        ("Race day", 3, O, 25, ""),
     ]),
    ("Read 12 books this year", "Personal", S, "low", -45, 80, "",
     "One a month. Seven done.", [
        ("Books 1 to 3", 3, S, -40, ""),
        ("Books 4 to 6", 3, S, -25, ""),
        ("Book 7: Atomic Habits", 1, S, -8, ""),
        ("Book 8: The Checklist Manifesto", 1, S, 4, "doing"),
        ("Books 9 and 10", 2, S, 40, ""),
        ("Books 11 and 12", 2, S, 78, ""),
     ]),
    ("Sponsor the Herat tech meetup", "Marketing", L, "low", -28, 15, "dropped",
     "Dropped: the organisers moved it to next year.", [
        ("Ask the organisers what a sponsor gets", 1, L, -26, ""),
        ("Design a banner", 2, S, -12, "cancel"),
        ("Prepare a ten-minute talk", 2, O, 5, "cancel"),
     ]),
]

NOTES = {
    "Fix the menu on small phones": "The menu covers the logo below 360 px. Test on the old Samsung in the drawer.",
    "Follow up the Kabul pharmacy leads": "Eleven names in the sheet Laila shared. Call before noon - they are busy after.",
    "Make the two offers": "Salaries agreed with Ahmad on Tuesday. Offers go out by email, then a call.",
    "Sync when the connection comes back": "Two orders edited on two phones while offline: the later one must not silently win.",
    "Stories 10 to 12": "Waiting for two customers to send their photos.",
    "Check references": "One referee is travelling until the weekend.",
    "Enter the unpaid invoices": "38 invoices, oldest first.",
}

PRIORITY_BY_SIZE = {1: "normal", 2: "normal", 3: "normal", 4: "high", 5: "high"}

made_goals = 0
made_tasks = 0
finish = []      # (task id, who, day it was finished)
start = []       # (task id, who)
cancel = []      # (task id, who)
closing = []     # (goal id, owner, end)

for title, category, owner, priority, started, target, end, why, tasks in GOALS:
    as_(owner)
    g = create("/goals", {
        "title": title, "description": why, "category_id": cats[category], "owner_id": users[owner],
        "priority": priority, "start_date": day(started), "target_date": day(target),
    })
    made_goals += 1
    if end:
        closing.append((g["id"], owner, end))
    for t_title, size, who, due, state in tasks:
        # The owner hands out the work; people also write down their own.
        as_(who if rng.random() < 0.45 else owner)
        prio = PRIORITY_BY_SIZE[size]
        if state == "late" or (priority == "high" and -1 <= due <= 1):
            prio = "urgent" if state == "late" and size >= 3 else "high"
        elif priority == "low":
            prio = "low"
        t = create("/tasks", {
            "title": t_title, "goal_id": g["id"], "assignee_id": users[who], "due_date": day(due),
            "priority": prio, "weight": size, "notes": NOTES.get(t_title),
        })
        made_tasks += 1
        if state == "cancel":
            cancel.append((t["id"], who))
        elif state == "doing":
            start.append((t["id"], who))
        elif state == "done":
            finish.append((t["id"], who, min(due, 0)))
        elif state == "" and due < 0:
            # Finished around its day: usually on time, sometimes a day or two either side.
            done_day = min(-1, due + rng.choice([-2, -1, -1, 0, 0, 0, 0, 1, 2]))
            finish.append((t["id"], who, done_day))

for tid, who in start:
    as_(who)
    move("/tasks", tid, "doing")

for tid, who in cancel:
    as_(who)
    move("/tasks", tid, "cancelled")

for tid, who, done_day in finish:
    as_(who)
    if rng.random() < 0.5:
        move("/tasks", tid, "doing")
    move("/tasks", tid, "done")
    if done_day < 0:
        amend("/tasks", tid, done_on=day(done_day))

for gid, owner, end in closing:
    as_(owner)
    if end == "planned":
        move("/goals", gid, "planned")
    elif end == "dropped":
        move("/goals", gid, "dropped")
    else:
        move("/goals", gid, "achieved")
        amend("/goals", gid, achieved_on=day(int(end.split(":")[1])))

# The notices about six weeks of handing out work have been seen. What the
# bell shows a visitor is what the reminders raise for today.
for who in (A, L, S, O):
    as_(who)
    call("POST", "/notifications/read-all", {})

as_("admin")
late = len(rows("/tasks?f[overdue]=true"))
due_today = len(rows("/tasks?f[today]=true"))
done = len(rows("/tasks?f[status][in]=done"))
print(f"activity: {made_goals} goals, {made_tasks} tasks ({done} finished, {due_today} on today's list, {late} overdue)")
for g in rows("/goals?sort=title"):
    print(f"  {g['status']:9} {int(g['progress']):3d}%  {g['title']}")
