"""Run both local services with one Python interpreter. Ctrl+C stops both."""

from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent


def main():
    for port in (8000, 8501):
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                raise SystemExit(f"Port {port} is busy. Stop the other service and try again.") from None
    processes = []

    def start(*args):
        proc = subprocess.Popen([sys.executable, "-m", *args], cwd=ROOT)
        processes.append(proc)
        return proc

    try:
        backend = start("uvicorn", "api:app", "--host", "127.0.0.1", "--port", "8000",
                        "--no-access-log")
        for _ in range(240):
            if backend.poll() is not None:
                raise SystemExit("FastAPI failed to start. Check the error above.")
            try:
                with urlopen("http://127.0.0.1:8000/health", timeout=1) as response:
                    if response.status == 200:
                        break
            except OSError:
                time.sleep(0.25)
        else:
            raise SystemExit("FastAPI did not become ready within 60 seconds.")
        start("streamlit", "run", "app.py", "--server.address=127.0.0.1", "--server.port=8501")
        print("AI Tutor: http://127.0.0.1:8501  |  API: http://127.0.0.1:8000/docs", flush=True)
        while all(proc.poll() is None for proc in processes):
            time.sleep(0.5)
        if any(proc.returncode for proc in processes):
            raise SystemExit("A service stopped unexpectedly.")
    except KeyboardInterrupt:
        pass
    finally:
        for proc in reversed(processes):
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()


if __name__ == "__main__":
    main()
