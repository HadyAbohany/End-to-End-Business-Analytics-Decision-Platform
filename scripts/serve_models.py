"""Start the local gateway and the three standalone inference APIs."""
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
SERVICES = {"SHIPPING": ("app.inference.shipping", 8001),
            "CX": ("app.inference.customer_service", 8002),
            "PLANNING": ("app.inference.planning", 8003)}


def main():
    gateway_env = {**os.environ, **{f"OLIST_{name}_URL": f"http://127.0.0.1:{port}"
                                   for name, (_, port) in SERVICES.items()}}
    pinned_workspace = ROOT / ".local-access" / "employee-demo-workspace"
    if gateway_env.get("OLIST_LOCAL_DEMO") == "1" and pinned_workspace.is_file():
        gateway_env.setdefault("OLIST_DEMO_WORKSPACE_ID", pinned_workspace.read_text().strip())
    children = []
    try:
        for module, port in [*SERVICES.values(), ("app.api", 8000)]:
            process = subprocess.Popen([sys.executable, "-m", "uvicorn", module + ":app",
                                        "--host", "127.0.0.1", "--port", str(port)],
                                       cwd=ROOT, env=gateway_env if port == 8000 else os.environ)
            children.append(process)
        while all(p.poll() is None for p in children):
            time.sleep(0.5)
        return next(p.returncode or 1 for p in children if p.returncode is not None)
    except KeyboardInterrupt:
        return 0
    finally:
        for p in children:
            if p.poll() is None:
                p.terminate()
        for p in children:
            p.wait()


if __name__ == "__main__":
    def stop(signum, frame):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, stop)
    sys.exit(main())
