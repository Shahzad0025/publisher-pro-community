# Publisher Pro Community Edition

A small self-hosted task scheduler for creators, developers and small businesses. MIT licensed, written in Python using only the standard library.

## Current scope

This is an early MVP: a persistent SQLite job queue, delayed execution of trusted local commands, opt-in bounded retries with backoff, execution timeouts, single-worker locking, interrupted-job review, and optional Telegram status notifications. It does not currently include social platform integrations, media processing, recurring jobs or a web dashboard.

## Quick start

Requires Linux and Python 3.10 or newer.

```sh
git clone https://github.com/Shahzad0025/publisher-pro-community.git
cd publisher-pro-community
python3 scheduler.py add -- python3 -c 'print(123)'
python3 scheduler.py run --once
python3 scheduler.py list
python3 -m unittest -v
```

Use `run` without `--once` to keep the worker active. A delayed job can be added with `add --delay 60 -- python3 my_task.py`. Use `--db PATH` before the subcommand to select a different queue. The default queue is in the current user's home directory.

## Safety and retries

Run as an unprivileged user. Only enqueue commands you trust, never accept jobs from untrusted remote users. Command arguments are persisted in SQLite; do not put secrets in them. The worker does not invoke a shell automatically and discards subprocess output. Retries are disabled by default; enable them only for idempotent tasks, for example with `add --retries 2 -- python3 my_task.py`. Interrupted jobs are marked for manual review rather than silently replayed. A timeout does not guarantee that all descendant processes have stopped. This is not a sandbox or a distributed scheduler.

Optional Telegram alerts use the environment variables TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID. Keep real values outside version control. Notification failure does not roll back a job. Live Telegram delivery has not yet been integration-tested.

## Contributing

Report reproducible bugs and propose improvements through GitHub issues. Run the unit tests before submitting a pull request. Never include credentials, private customer data or production databases.

## Roadmap

- Better job inspection and cancellation
- Recurring schedules and structured local logs
- Optional dashboard and authorized platform integrations

These are proposed features, not implemented functionality. See LICENSE for the MIT license.
