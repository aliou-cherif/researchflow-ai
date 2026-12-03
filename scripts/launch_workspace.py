"""Windows launcher support. Keep the normal headless CLI and open its bound loopback URL."""
import re
import signal
import subprocess
import sys
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# The pinned Streamlit server logs this only after uvicorn has bound and completed startup.
STARTED = re.compile(r"\bUvicorn server started on 127\.0\.0\.1:(\d+)\s*$")


def main() -> int:
    try:
        # Importing the entry point checks the real UI and graph imports without running a turn.
        import streamlit_app  # noqa: F401
        import uvicorn  # noqa: F401
        from streamlit.web import cli  # noqa: F401
    except (ImportError, OSError) as exc:
        print(f"ResearchFlow could not load its application dependencies ({type(exc).__name__}).")
        return 3

    command = [sys.executable, "-u", "-m", "streamlit", "run", "streamlit_app.py",
               "--server.address=127.0.0.1", "--server.headless=true", "--logger.level=info",
               "--browser.gatherUsageStats=false"]
    print("Starting ResearchFlow AI. Keep this window open. Press Ctrl+C here to stop.", flush=True)
    # Both processes share the console so Streamlit receives the same shutdown signal.
    if sys.platform == "win32":
        signal.signal(signal.SIGBREAK, signal.default_int_handler)
    with subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, errors="replace") as server:
        assert server.stdout is not None
        opened = False
        try:
            for line in server.stdout:
                print(line, end="", flush=True)
                match = STARTED.search(line) if not opened else None
                if match:
                    opened = True
                    url = f"http://127.0.0.1:{match[1]}/"
                    print(f"Open ResearchFlow at {url}", flush=True)
                    try:
                        webbrowser.open(url, new=2)
                    except (OSError, webbrowser.Error):
                        print("Open the address above in your browser.", flush=True)
        except KeyboardInterrupt:
            # The console already delivered Ctrl+C (or Ctrl+Break) to the child.
            pass
        return server.wait()


if __name__ == "__main__":
    raise SystemExit(main())
