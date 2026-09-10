# Prompt: deploy a second project onto my existing VPS

Copy everything below the line and give it to the AI working on the new
project. Fill in the four bracketed values first.

---

I have a Hostinger VPS that already runs one production app. I want you to
deploy THIS project onto the same server alongside it, without breaking what
is already running.

## My details

- VPS IP: `2.25.134.7`, root SSH access, Ubuntu 24.04 LTS
- Existing app lives at `/opt/orbitscanner`, serving `scan.orb-itworks.com`
- Existing systemd services: `orbit-api` (port 8000), `orbit-web` (port 3000)
- Nginx is installed and already terminating SSL via Certbot
- New project should be served at: `[SUBDOMAIN.orb-itworks.com]`
- New project's GitHub repo: `[REPO URL]`
- New project's stack: `[e.g. Next.js only / Next.js + FastAPI / Node API]`

## How the existing setup works — copy this pattern

The first project was deployed like this, and it works well. Follow the same
shape so both apps are managed identically.

**Layout.** Code lives in `/opt/<appname>`, cloned straight from GitHub. Deploys
are `git pull` on the server — no rsync, no FTP, no building locally.

**Process management.** Each long-running process is a systemd service with
`Restart=always`, so it survives crashes and reboots. Services bind to
`127.0.0.1` only, never `0.0.0.0` — Nginx is the only thing exposed publicly.

**Reverse proxy.** Nginx maps hostnames to local ports. SSL via Certbot.

**Secrets.** `.env` files live only on the server, are gitignored, and are never
committed. `.env.example` documents required keys with dummy values.

**One-command updates.** A `deploy/update.sh` script does: pull, install deps,
build, restart services, report status.

## CRITICAL — do not break the existing app

These are the things most likely to take the running site down. Treat each as a
hard requirement.

1. **Pick unused ports.** 8000 and 3000 are taken. Use 3001, 8001, or higher.
   Check first: `ss -tlnp | grep -E ':(3000|3001|8000|8001)'`

2. **The existing Nginx config is `listen 80 default_server`** and has
   `server_name _;` — it currently catches ALL hostnames. If you add a second
   site naively, routing becomes ambiguous and requests may hit the wrong app.
   Before adding anything, read `/etc/nginx/sites-available/orbitscanner`, then
   give the existing server block its real hostname
   (`server_name scan.orb-itworks.com;`) and give the new app its own separate
   server block with its own `server_name`. Show me this change before applying
   it.

3. **Never run `certbot --nginx` in a way that rewrites the existing block.**
   Request a certificate only for the new subdomain: `certbot --nginx -d <new>`

4. **Use a distinct service name** (`<appname>-web`, not `orbit-web`) and a
   distinct app directory. Never `systemctl restart orbit-*`.

5. **Do not run the existing project's `deploy/setup-vps.sh`.** It writes
   `/etc/nginx/sites-enabled/`, removes the default site, and registers
   `orbit-*` services. Write a new script for this project instead.

6. **Check free memory before deploying** (`free -h`). Node builds are
   memory-hungry; on a small VPS a second `npm run build` can OOM and kill the
   running app. If RAM is tight, tell me — adding swap first is the fix.

## What I want you to produce

1. `deploy/setup-vps.sh` — one-time setup for this project: clone, install
   dependencies, build, write systemd unit(s), write a NEW Nginx server block,
   reload. Idempotent: safe to run twice.

2. `deploy/update.sh` — pull, install, build, restart, print service status.

3. `deploy/README.md` — the exact commands I run, in order, as a beginner. I
   am not a sysadmin. Assume I know only `ssh`, `nano`, and copy/paste. Say
   what each command does and what output means success.

4. `.env.example` — every required variable with dummy values and a comment
   explaining each.

## Ground rules

- **Quote every path containing spaces** in shell scripts and systemd units.
  Unquoted paths cause systemd `status=203/EXEC` failures that are hard to
  diagnose.

- **`.env` password values must be wrapped in double quotes.** An unquoted `#`
  starts a comment, silently truncating the value — this cost me a day of
  debugging a "wrong" SMTP password that was actually correct.

- **Anything named `NEXT_PUBLIC_*` is baked in at build time**, not read at
  runtime. Changing it requires a rebuild, not a restart. Order matters: edit
  env first, then build. Say this explicitly in the README.

- **Set proxy timeouts deliberately.** Nginx defaults to 60s. If any request
  takes longer, set `proxy_read_timeout` to cover it or requests get cut off
  mid-flight.

- **Never commit secrets.** Before any commit, verify `.env*` is gitignored.
  Service-role/admin keys must never carry a `NEXT_PUBLIC_` prefix or appear in
  client-side code.

- **Verify, don't assume.** After each step, run a command that proves it
  worked — `systemctl is-active <svc>`, `curl -s -o /dev/null -w "%{http_code}"
  https://<domain>` — and show me the output. Report failures honestly rather
  than reporting success.

- **Ask before anything destructive.** Removing Nginx configs, deleting
  directories, `systemctl disable`, or touching anything under `/opt/orbitscanner`
  needs my approval first.

## DNS

Tell me exactly what record to add in Hostinger (type, name, value) and when to
add it — before or after Certbot. Certbot fails if DNS has not propagated.

## Start here

Before writing anything: SSH in and inspect the current state — running
services, listening ports, existing Nginx configs, free disk and RAM. Show me
what you found and your plan. Then wait for my go-ahead.
