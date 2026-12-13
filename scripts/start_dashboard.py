"""Start missing local Forge services. Ctrl+C stops only processes launched here."""
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
import urllib.request

from backend.local_pg import main as start_database, PORT

ROOT = Path(__file__).resolve().parents[1]


def listening(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=.4):
            return True
    except OSError:
        return False


def main():
    node = shutil.which("node")
    vite = ROOT / "dashboard/node_modules/vite/bin/vite.js"
    if not node or not vite.exists():
        sys.exit("Install Node and run npm ci in dashboard first.")
    if not os.getenv("FORGE_DATABASE_URL") and not listening(PORT):
        start_database("start")
    services = {}
    for port, module in enumerate(("erp", "forge_api", "agent_api", "impact_api", "recovery_api", "approval_api"), 8042):
        services[port] = ([sys.executable, "-m", "uvicorn", "backend."+module+":app",
                           "--host", "127.0.0.1", "--port", str(port)], ROOT)
    services[5173] = ([node, str(vite)], ROOT / "dashboard")
    children = {}
    try:
        for port, (cmd, cwd) in services.items():
            if not listening(port):
                children[port] = subprocess.Popen(cmd, cwd=cwd)
        for port in services:
            url = f"http://127.0.0.1:{port}/" + ("openapi.json" if port != 5173 else "")
            for _ in range(120):
                if port in children and children[port].poll() is not None:
                    sys.exit(f"Service failed on port {port}")
                try:
                    with urllib.request.urlopen(url, timeout=2) as response:
                        if b"Forge" not in response.read():
                            sys.exit(f"Unexpected service on port {port}")
                    break
                except OSError:
                    time.sleep(.5)
            else:
                sys.exit(f"Timeout on port {port}")
        print("Forge is ready at http://127.0.0.1:5173/", flush=True)
        while children:
            time.sleep(1)
            for port, process in children.items():
                if process.poll() is not None:
                    sys.exit(f"Service on port {port} stopped")
    except KeyboardInterrupt:
        pass
    finally:
        for process in children.values():
            if process.poll() is None:
                process.terminate()
        for process in children.values():
            process.wait()


if __name__ == "__main__":
    main()
