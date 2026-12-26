"""Run the page journey against this checkout's real local Python server."""
import os
from pathlib import Path
import subprocess
import sys
from threading import Thread
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from server import WorkbenchHandler, WorkbenchServer


def main():
    with WorkbenchServer(("127.0.0.1", 0), WorkbenchHandler) as service:
        url = f"http://127.0.0.1:{service.server_port}/"
        runner = Thread(target=service.serve_forever, daemon=True)
        runner.start()
        try:
            for resource in ("station.html", "station/reference.py", "assets/station-data.js",
                             "chapters/00-engineering-launchpad.html", "station/signoff.py", "station/handoff.py",
                             "MAINTENANCE.md", "README.md", "labs/agent_builder/metering.py"):
                with urllib.request.urlopen(url + resource, timeout=10) as response:
                    assert response.status == 200 and response.read(30)
            subprocess.run(["node", "tests/reading.cjs"], cwd=ROOT, timeout=90, check=True,
                           env={**os.environ, "BOOK_URL": url, "BOOK_PYTHON": "1"})
        finally:
            service.shutdown()
            runner.join()


if __name__ == "__main__":
    main()
