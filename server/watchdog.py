"""Keep the HTTP service available after an unexpected interpreter exit."""

import subprocess
import sys
import time
from pathlib import Path


def main():
    root = Path(__file__).resolve().parents[1]
    while True:
        child = subprocess.Popen(
            [sys.executable, "-X", "utf8", "-m", "server.http_server"], cwd=root
        )
        try:
            if child.wait() == 0:
                return
        except KeyboardInterrupt:
            child.terminate()
            child.wait()
            return
        time.sleep(2)


if __name__ == "__main__":
    main()
