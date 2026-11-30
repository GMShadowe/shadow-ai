# collector

Takes the landing page's waitlist sign-ups and counts visits, on our own
server. Python 3.9+ standard library and one SQLite file; nothing to install.

No cookies, and no IP address is stored. A visitor is a hash of IP + browser
with a salt that changes daily and is kept only in memory, so a day's visits
can be counted but nobody can be followed across days. Browsers that send
Global Privacy Control aren't counted at all.

## Run it

```bash
STATS_PASSWORD='something long' python3 collector.py
```

| Variable | Default | |
|---|---|---|
| `ALLOWED_ORIGINS` | `https://ai.shdw.co.in` | Comma-separated sites allowed to post |
| `STATS_PASSWORD` | unset | Turns on `/stats` and `/waitlist.csv` (any username) |
| `COLLECT_DB` | `collector.db` | SQLite file |
| `HOST` / `PORT` | `127.0.0.1` / `8787` | Where it listens |
| `TRUST_PROXY` | unset | `1` to read the visitor's address from `X-Forwarded-For`; only behind your own proxy |

It speaks plain HTTP, so put it behind something that does HTTPS on a public
name (Caddy, nginx, or a Cloudflare Tunnel), e.g. `collect.shdw.co.in`, with
`TRUST_PROXY=1`. Caddy:

```
collect.shdw.co.in {
    reverse_proxy 127.0.0.1:8787
}
```

Then set `NEXT_PUBLIC_COLLECT_URL=https://collect.shdw.co.in` in Netlify's
environment variables and redeploy. Until it is set, the form keeps posting
to Netlify Forms and nothing is counted.

To keep it running (systemd):

```ini
[Service]
WorkingDirectory=/srv/collector
Environment=STATS_PASSWORD=... TRUST_PROXY=1
ExecStart=/usr/bin/python3 collector.py
Restart=always

[Install]
WantedBy=multi-user.target
```

## Read it

- `https://collect.shdw.co.in/stats`: the dashboard. Visits and sign-ups per day (7, 30 or 90 days),
  the funnel (saw the page, started the form, joined), referrers,
  `utm_source`, devices, the waitlist by computer and the latest sign-ups. It refreshes every minute; `/stats.json?days=30` is the same data
- `https://collect.shdw.co.in/waitlist.csv`: every sign-up

## Test

```bash
python3 -m unittest test_collector
```
