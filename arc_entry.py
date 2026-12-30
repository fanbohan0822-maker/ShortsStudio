"""Add or remove a standalone local workspace link in the running ArcReel container."""
import argparse
import subprocess
import tempfile
from pathlib import Path

TARGET = "shortsstudio-arc:/app/frontend/dist/index.html"
LINK = b"""<!-- ShortsStudio local extension -->
<a href="http://127.0.0.1:1242/" target="_blank" rel="noopener noreferrer"
style="position:fixed;bottom:14px;left:14px;z-index:1200;background:#173d36;color:#a1f7d7;border:1px solid #458275;border-radius:20px;padding:7px 14px;font:14px sans-serif;text-decoration:none;box-shadow:0 3px 12px #0002">
&#25972;&#23395;&#31649;&#29702; &#8599;</a>
"""


def update(raw, remove=False):
    if raw.count(b"</body>") != 1:
        raise ValueError("Unexpected ArcReel entry")
    clean = raw.replace(LINK, b"")
    if b"ShortsStudio local extension" in clean:
        raise ValueError("Unknown entry version")
    return clean if remove else clean.replace(b"</body>", LINK+b"</body>")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--remove", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)/"index.html"
        subprocess.run(["docker", "cp", TARGET, str(path)], check=True)
        raw = path.read_bytes()
        changed = update(raw, args.remove)
        if changed != raw:
            path.write_bytes(changed)
            subprocess.run(["docker", "cp", str(path), TARGET], check=True)


if __name__ == "__main__":
    main()
