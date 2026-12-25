"""Package only committed backend code and pin the release by content hash."""

import hashlib
import io
import os
from pathlib import Path
import subprocess
import zipfile

import psycopg


ROOT = Path(__file__).resolve().parents[1]


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def package(revision):
    files = git("ls-tree", "-r", "--name-only", revision, "--", "tutor").decode().splitlines()
    names = ["api.py", "requirements-render.txt", *(n for n in files if n.endswith(".py"))]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        for name in names:
            archive.writestr(zipfile.ZipInfo(name), git("show", f"{revision}:{name}"),
                             compress_type=zipfile.ZIP_DEFLATED)
    return buf.getvalue()


def main():
    revision = git("rev-parse", "HEAD").decode().strip()
    archive = package(revision)
    digest = hashlib.sha256(archive).hexdigest()
    conninfo = os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://", 1)
    with psycopg.connect(conninfo) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS orbit.backend_release (
            digest text PRIMARY KEY, revision text NOT NULL, archive bytea NOT NULL,
            created_at timestamptz DEFAULT now())""")
        db.execute("""INSERT INTO orbit.backend_release(digest, revision, archive)
                      VALUES (%s, %s, %s) ON CONFLICT (digest) DO NOTHING""",
                   (digest, revision, archive))
        stored = db.execute("SELECT archive FROM orbit.backend_release WHERE digest = %s",
                            (digest,)).fetchone()[0]
        if bytes(stored) != archive:
            raise RuntimeError("Release readback mismatch")
    print("Release:", revision, "bytes:", len(archive))
    print("Docker command: python /etc/secrets/orbit_boot.py", digest)


if __name__ == "__main__":
    main()
