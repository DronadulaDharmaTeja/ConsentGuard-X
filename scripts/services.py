"""Foreground, local development only. Never connects to an external host."""
import secrets
import subprocess
import sys
import time
from pathlib import Path

from redis import Redis

root = Path(__file__).resolve().parents[1]
local = root / ".local"
bin_dir = local / "node_modules/@embedded-postgres/windows-x64/native/bin"
cluster = local / "pg"
password = local / "pgpass"
config = local / "redis.conf"
server = next((local / "redis").glob("*/redis-server.exe"))

if not password.exists():
    password.write_text(secrets.token_hex(24))
if not cluster.exists():
    subprocess.run([bin_dir / "initdb.exe", "-D", cluster, "-U", "cg",
                    "--pwfile", password, "-A", "scram-sha-256", "-E", "UTF8",
                    "--locale=C"], check=True)
if not config.exists():
    config.write_text('bind 127.0.0.1\nport 16379\nsave ""\nappendonly no\nrequirepass '
                      + secrets.token_hex(24) + '\n')
secret = config.read_text().split()[-1]
env = root / ".env"
if not env.exists():
    with env.open("x") as f:
        f.write(f"DATABASE_URL=postgresql+pg8000://cg:{password.read_text().strip()}@127.0.0.1:15432/postgres\n"
                f"REDIS_URL=redis://:{secret}@127.0.0.1:16379/0\n")

subprocess.run([sys.executable, root / "scripts/init-key.py"], check=True)
client = Redis(host="127.0.0.1", port=16379, password=secret, socket_timeout=2)
ctl = [bin_dir / "pg_ctl.exe", "-D", cluster]
subprocess.run([*ctl, "-l", local / "postgres.log", "-o", "-h 127.0.0.1 -p 15432", "start"], check=True)
try:
    with (local / "redis.log").open("ab") as log:
        proc = subprocess.Popen([server, "redis.conf"], cwd=local, stdout=log, stderr=log,
                                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
        try:
            time.sleep(1)
            if proc.poll() is not None or not client.ping():
                raise RuntimeError("Redis failed, see .local/redis.log")
            print("Local PostgreSQL and Redis ready. Ctrl+C stops both.", flush=True)
            while proc.poll() is None and not (local / "stop").exists():
                time.sleep(0.5)
            (local / "stop").unlink(missing_ok=True)
        except KeyboardInterrupt:
            pass
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait()
finally:
    subprocess.run([*ctl, "stop", "-m", "fast"], check=True)

