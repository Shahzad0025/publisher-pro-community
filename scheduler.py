"""A local, single-worker scheduler for trusted commands on Linux."""
import argparse
import fcntl
import json
import os
import sqlite3
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path


def connect(path):
    db = sqlite3.connect(path, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute('''CREATE TABLE IF NOT EXISTS jobs (
        id INTEGER PRIMARY KEY, argv TEXT NOT NULL, due REAL NOT NULL,
        status TEXT NOT NULL DEFAULT 'queued', attempts INTEGER NOT NULL DEFAULT 0,
        retries INTEGER NOT NULL, timeout INTEGER NOT NULL, result TEXT)''')
    db.commit()
    return db


def enqueue(db, argv, delay=0, retries=0, timeout=60, now=None):
    if not argv or delay < 0 or retries < 0 or timeout < 1:
        raise ValueError('invalid job settings')
    with db:
        cur = db.execute('INSERT INTO jobs(argv,due,retries,timeout) VALUES(?,?,?,?)',
                         (json.dumps(argv), (time.time() if now is None else now)+delay, retries, timeout))
        return cur.lastrowid


def recover(db):
    # An interrupted job may already have caused side effects. Never blindly replay it.
    with db:
        return db.execute("UPDATE jobs SET status='review', result='worker interrupted' WHERE status='running'").rowcount


def notify(job_id, status):
    token = os.environ.get('TELEGRAM_BOT_TOKEN')
    chat = os.environ.get('TELEGRAM_CHAT_ID')
    if not token or not chat:
        return
    data = urllib.parse.urlencode({'chat_id': chat, 'text': f'Publisher Pro job {job_id}: {status}'}).encode()
    try:
        with urllib.request.urlopen(f'https://api.telegram.org/bot{token}/sendMessage', data=data, timeout=5) as response:
            response.read(1024)
    except Exception:
        print('Telegram notification failed', flush=True)


def run_one(db, now=None, runner=subprocess.run, notifier=notify):
    clock = time.time if now is None else lambda: now
    with db:
        db.execute('BEGIN IMMEDIATE')
        job = db.execute("SELECT * FROM jobs WHERE status='queued' AND due<=? ORDER BY due,id LIMIT 1", (clock(),)).fetchone()
        if job is None:
            return False
        db.execute("UPDATE jobs SET status='running',attempts=attempts+1 WHERE id=?", (job['id'],))
    try:
        proc = runner(json.loads(job['argv']), shell=False, timeout=job['timeout'],
                      stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        result = f'exit {proc.returncode}'
        ok = proc.returncode == 0
    except subprocess.TimeoutExpired:
        result, ok = 'timeout', False
    except OSError:
        result, ok = 'could not execute', False
    attempts = job['attempts'] + 1
    status = 'done' if ok else ('queued' if attempts <= job['retries'] else 'failed')
    due = clock() + min(3600, 30 * 2**min(attempts-1, 7))
    with db:
        db.execute('UPDATE jobs SET status=?,due=?,result=? WHERE id=?', (status,due,result,job['id']))
    notifier(job['id'], status)
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', default=str(Path.home()/'.local/state/publisher-pro/jobs.sqlite3'))
    sub = parser.add_subparsers(dest='action', required=True)
    add = sub.add_parser('add')
    add.add_argument('--delay', type=int, default=0)
    add.add_argument('--retries', type=int, default=0)
    add.add_argument('--timeout', type=int, default=60)
    add.add_argument('argv', nargs=argparse.REMAINDER)
    sub.add_parser('list')
    run = sub.add_parser('run')
    run.add_argument('--once', action='store_true')
    args = parser.parse_args()
    os.umask(0o077)
    path = Path(args.db).expanduser().resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    with connect(path) as db:
        if args.action == 'add':
            argv = args.argv[1:] if args.argv[:1] == ['--'] else args.argv
            try:
                print(enqueue(db, argv, args.delay, args.retries, args.timeout))
            except ValueError as exc:
                parser.error(str(exc))
        elif args.action == 'list':
            for row in db.execute('SELECT id,status,attempts,due,result FROM jobs ORDER BY id'):
                print(json.dumps(dict(row)))
        else:
            with open(str(path)+'.lock', 'a') as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    parser.error('another worker is active')
                recover(db)
                while True:
                    worked = run_one(db)
                    if args.once:
                        break
                    if not worked:
                        time.sleep(2)


if __name__ == '__main__':
    main()
