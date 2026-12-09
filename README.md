# KPI TRACKER

Sales activity tracker for Harsh Patel’s life insurance team. Agents log daily dials and each sale. The app ranks the team, estimates upfront pay, and shows the Friday paycheck. Every date and payday uses **America/New_York**, including daylight saving time. Past months stay stored as entered. Nothing rolls them up or deletes them by age.

## Accounts

Passwords are hashed with Argon2. Nothing in the database is stored in plain text.

| Who | Username | Password |
| --- | --- | --- |
| Admin (display name Harsh Patel) | `harsh` | `ADMIN_PASSWORD` only. Required to seed. There is no default in the repo. |
| Agents | First name, lowercase (`maria`) | Team password from `TEAM_PASSWORD`. Required. There is no default in the repo. |

Usernames are case-insensitive at login. `Maria` and `maria` are the same account.

Agents can create their own login from **Create login** on the sign-in page when `TEAM_PASSWORD` is set. If it is unset, sign-up stays disabled and shows an error instead of creating an account. They enter a first name, an optional last name (used only for the display name), and the team password. That team password becomes their login password. If the first name is already taken, the page tells them to ask Harsh, who can set a different username. The username `harsh` cannot be created this way. New accounts are active agents and show on the leaderboard immediately.

Harsh can also add an agent. The username starts as the first name in lowercase and can be edited. The password field is filled with the team password. Resetting an agent sets the password back to the team password. Agents are not forced to change it, and anyone can change their own password from **More → Change password**.

Deactivating an agent hides them from the leaderboard and blocks login. Removing an agent deletes their activity and sales. The `harsh` admin account cannot be deactivated, removed, or renamed.

## What agents log

**Daily Tracker** is the page after login. It shows one date, today by default, and does not accept a future date. Today is the America/New_York date, so the count starts over at midnight Eastern rather than midnight UTC. Each day is stored on its own and is not cleared when the next day starts. Dials, pick ups, appointments, and sits save on each tap into that day’s activity row. Closes and AP save on each tap into that day’s sales, which is what the leaderboard already totals. Earlier days stay on the date picker. Minus stops at zero.

**Log a sale:** submission date and time (defaults to now, Eastern, and can be edited when someone logs later), optional client first name or initials, carrier, product, annual premium, and notes. Each sale is one close and adds its premium. Agents edit and delete their own sales. Harsh can do that for anyone.

An agent cannot open admin pages or write another person’s activity or sales.

## Pay

Rates live in [`data/comp.json`](data/comp.json):

- Commission rate `0.60`
- Advance rate `0.65` (upfront advance is ALP × 60% × 65%)
- Monthly producer-bonus tiers

A **$10,000** month-to-date ALP estimates to **$3,900** upfront, a **19%** bonus of **$1,900**, and **$5,800** upfront + bonus.

The Friday paycheck is the upfront advance only. The producer bonus stays monthly and is not added to that check. Figures are estimates from premium logged here, not official net ALP. Actual pay depends on issued and net ALP, chargebacks, and carrier statements. Agents see only their own pay. Leaderboards still show AP for the whole team.

### Payday

Agents are paid on Fridays. The cutoff is **Wednesday 4:00 PM America/New_York**.

- Submitted before Wednesday 4:00 PM ET → that week’s Friday.
- Submitted at or after Wednesday 4:00 PM ET → the next Friday.

The cutoff is built as 4:00 PM Eastern wall time, so daylight saving time changes the UTC instant and does not move the cutoff to 3:00 or 5:00 PM. The sale form has a **Submitted at** field because an agent may enter the deal later than it was turned in.

The home page shows the next paycheck, a countdown to the next Wednesday 4:00 PM cutoff, and a list of upcoming paychecks.

## Leaderboard

The default view is an **All stats** table: one row per active agent, including zeros, with Rank, Agent, Dials, Pick Ups, Appts, Sits, Closes, and AP. A Team Total row is at the bottom. Column headers sort that column descending through `?metric=`, and the same metric links still work. The default sort is AP, then closes, then dials. The first three places use gold, silver, and bronze. **Dials** is a separate ranking on the same page: active agents ordered only by dials. Today, This Week (Monday–Sunday), and This Month are the main tabs. This Year and All Time are secondary. A month picker opens any month from the first stored entry through the current month, and that month uses the same view.

**Monthly History** lists each of those months with team totals and every agent's numbers for that month. Activity and sales rows stay in the database. CSV export accepts `?month=YYYY-MM` and otherwise includes every month.

## New Agent Setup

**More → New Agent Setup** is the place for onboarding pages.

- The license-fee sheet is [`data/license_fees.json`](data/license_fees.json). Hawaii is **Not listed** because the source sheet does not include it. Fees can change; confirm with the state or NIPR before applying.
- To add another file-based page, add a `Page` in [`app/content.py`](app/content.py) and a template. The nav reads the registry, so the new page shows up without rewriting the menu.
- Harsh can also paste a plain-text page under **Admin → Setup pages**. It is stored in the database and listed in the same section.

## Producer bonus

**Producer Bonus** is its own nav item. The MTD NET ALP chart and tiers come from `data/comp.json`. The month picker shows that month's AP, tier, and estimated bonus. The current month is month-to-date. A closed month shows its final totals. Harsh sees every agent's numbers for the same month.

## Local setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
export SESSION_SECRET="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
export ADMIN_PASSWORD="choose-a-strong-password"
export TEAM_PASSWORD="replace-with-team-password"
python scripts/migrate.py
python scripts/seed.py
python wsgi.py
```

The app listens on `0.0.0.0` and `$PORT` (5000 if unset). With `DATABASE_URL` unset, it uses SQLite at `instance/dev.db`.

```bash
pytest
```

The seed creates only the `harsh` admin account. It does not add sample agents or sales. Running it again does not change an existing admin password.

## Environment variables

| Variable | Required | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | On Render | Postgres connection string. Omit locally to use SQLite. `postgres://` URLs are accepted. |
| `SESSION_SECRET` | Yes | Signs the session cookie. No default. |
| `ADMIN_PASSWORD` | For seed | Initial password for username `harsh`. No default. The seed refuses to run without it. |
| `TEAM_PASSWORD` | Yes | Team password for sign-up, new agents, and resets. No default. Sign-up is disabled until it is set. |
| `PORT` | On Render | HTTP port. The process binds `0.0.0.0:$PORT`. |

Session cookies are HTTP-only and `SameSite=Lax`. On Render they are also marked Secure. Five failed logins for a username in 15 minutes lock that username for the rest of the window. Sign-up attempts are limited the same way by IP.

`GET /health` needs no login and returns `{"ok", "db", "version"}`. It checks that the database answers and does not include secrets. Server errors are written as JSON logs and listed on **Admin → Status**, with today’s signup, activity, and sale counts.

## Deploy on Render

[`render.yaml`](render.yaml) defines a Python web service and a Postgres database in region `virginia` on the free plan. The free tier has no shell and no pre-deploy command, so migrate and seed run in the start command. The process also migrates again when it boots, because `create_app` applies migrations on startup.

Build command:

```bash
pip install -r requirements.txt
```

Start command:

```bash
python scripts/migrate.py && python scripts/seed.py && gunicorn wsgi:app --bind 0.0.0.0:$PORT --workers 1 --timeout 60
```

Migrate command:

```bash
python scripts/migrate.py
```

Seed command:

```bash
python scripts/seed.py
```

1. Connect the GitHub repo in the Render dashboard and create a Blueprint from `render.yaml`, or create a Python web service with the build and start commands above.
2. When prompted, set `ADMIN_PASSWORD` and `TEAM_PASSWORD`. Both are required. `SESSION_SECRET` is generated. `DATABASE_URL` is wired from the database.
3. Each start runs migrations, then the admin seed, then the web server. The seed creates username `harsh` only when that account is missing, and it does not change an existing admin password.

Free web services sleep after about 15 minutes of idle time, and free Postgres expires. For daily team use, change `plan` on the web service and database before relying on it (for example web `starter` and database `basic-256mb`).

The health check path is `/health`.
