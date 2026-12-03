# Security

## Reporting a vulnerability
Please do **not** open a public issue. Write to creative.info@gmx.de with a description and steps to reproduce.
You will get an answer within a few days.

## What to know
- Keys can start programs and send keystrokes — that is the purpose of the tool. Only use configuration files you trust
  (a `profiles.yaml` from someone else can run commands on your PC), and look at imported profiles before using them.
- The settings page binds to `127.0.0.1` only, rejects other `Host`/`Origin` values and requires a per-session token for
  every write. Do not expose it to a network (no port forwarding, no `0.0.0.0`).
- `config/ha_secrets.yaml` holds your Home Assistant token; it is git-ignored. Never commit it.
- The optional LibreHardwareMonitor integration reads a local web server (`localhost:8085`) and sends nothing out.
