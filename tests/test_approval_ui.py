"""Exercise the production bundle with a disposable database and a separate test key."""
import os
from pathlib import Path
import socket
import subprocess
from tempfile import TemporaryDirectory
import threading
import time
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
import uvicorn
from backend.local_pg import dsn


def run():
    database = "forge_ui_" + uuid4().hex
    url = make_conninfo(dsn(),dbname=database)
    with TemporaryDirectory() as folder, psycopg.connect(dsn(),autocommit=True) as db:
        db.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
        try:
            for name in ["DATABASE","GRAPH","AGENT","IMPACT","RECOVERY"]:
                os.environ["FORGE_"+name+"_URL"] = url
            with socket.socket() as sock:
                sock.bind(("127.0.0.1",0))
                port = sock.getsockname()[1]
                os.environ["FORGE_PORT"] = str(port)
                from backend import deploy
                deploy.approval_api.KEY = Path(folder)/"test.key"
                server = uvicorn.Server(uvicorn.Config(deploy.app,log_level="error"))
                thread = threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True)
                thread.start()
                try:
                    for _ in range(150):
                        if server.started:
                            break
                        time.sleep(.2)
                    if not server.started:
                        raise RuntimeError("UI test app did not start")
                    subprocess.run(["node","approval-smoke.cjs"],cwd=deploy.ROOT/"dashboard",
                                   env=dict(os.environ,TEST_KEY=deploy.approval_api.KEY.read_text()),
                                   check=True,timeout=120)
                finally:
                    server.should_exit = True
                    thread.join(15)
        finally:
            db.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(database)))


if __name__ == "__main__":
    run()
