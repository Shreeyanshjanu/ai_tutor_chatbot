"""Entry point mounted on Render's official Python image. Never log secret values."""

import hashlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile


def main(digest):
    if len(digest) != 64 or not all(ch in "0123456789abcdef" for ch in digest):
        raise SystemExit("Invalid release pin")
    work = Path(tempfile.mkdtemp(prefix="orbit-"))
    os.chdir(work)
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    print("Installing the PostgreSQL client...", flush=True)
    pip = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
           "--no-cache-dir", "--no-compile", "--only-binary=:all:", "--quiet"]
    subprocess.run([*pip, "psycopg[binary]>=3.2,<4"], check=True)
    import psycopg

    url = os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://", 1)
    with psycopg.connect(url, connect_timeout=15) as db:
        row = db.execute("SELECT archive FROM orbit.backend_release WHERE digest=%s",
                         (digest,)).fetchone()
    if not row or hashlib.sha256(row[0]).hexdigest() != digest:
        raise SystemExit("Release not found or checksum mismatch")
    with zipfile.ZipFile(io.BytesIO(row[0])) as archive:
        archive.extractall(work)
    print("Verified release", digest[:12], "Installing API dependencies...", flush=True)
    subprocess.run([*pip, "-r", "requirements-render.txt"], check=True)
    print("Launching FastAPI...", flush=True)
    os.execv(sys.executable, [sys.executable, "-m", "uvicorn", "api:app", "--host", "0.0.0.0",
                              "--port", os.environ.get("PORT", "10000"), "--no-access-log"])


if __name__ == "__main__":
    main(sys.argv[1])
