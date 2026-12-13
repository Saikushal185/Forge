"""Optional isolated Windows PostgreSQL cluster for development."""
import os
from pathlib import Path
import secrets
import subprocess
import sys

HOME = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Forge" / "postgres"
DATA = HOME / "db"
BIN = Path(os.environ.get("PG_BIN", r"C:\Program Files\PostgreSQL\18\bin"))
PORT = 55432


def dsn():
    if os.getenv("FORGE_DATABASE_URL"):
        return os.environ["FORGE_DATABASE_URL"]
    password = (HOME / "password").read_text().strip()
    return f"postgresql://forge:{password}@127.0.0.1:{PORT}/postgres"


def main(action):
    ctl = [BIN / "pg_ctl.exe", "-D", DATA]
    if action == "stop":
        subprocess.run([*ctl, "stop", "-m", "fast"], check=True)
        return
    HOME.mkdir(parents=True, exist_ok=True)
    if not (DATA / "PG_VERSION").exists():
        password = HOME / "password"
        if not password.exists():
            password.write_text(secrets.token_hex(32))
        subprocess.run([BIN / "initdb.exe", "-D", DATA, "-U", "forge",
                        "-A", "scram-sha-256", "--pwfile", password,
                        "-E", "UTF8", "--locale=C"], check=True)
    if subprocess.run([*ctl, "status"], capture_output=True).returncode:
        subprocess.run([*ctl, "-l", HOME / "server.log", "-o",
                        f"-h 127.0.0.1 -p {PORT}", "start"], check=True)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "start")
