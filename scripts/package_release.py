"""Build the source, bilingual demo and desktop skill ZIPs from the local HEAD commit."""

import argparse
import hashlib
import io
import os
from pathlib import Path
import re
import subprocess
import tempfile
from zipfile import ZipFile, ZipInfo

if __package__:
    from . import package_skill
else:
    import package_skill


ROOT = Path(__file__).resolve().parents[1]
PAGES = ("check.html", "comparison.html", "full.html", "index.html", "pilot.html", "report.html")
PRIVATE_PATH = re.compile(
    r"(?i)(?:^|/)(?:\.env(?:\.|$)|\.git/|\.venv/|runs/|_site/|__pycache__/|credentials?\.|secrets?\.)"
    r"|\.(?:(?:db|sqlite3?)(?:-wal|-shm|-journal)?|dpapi|tmp|csv|tsv|xlsx?|zip|key|pem|pfx|ps1|pyc|capture-lock)$"
)
PRIVATE_DATA = re.compile(
    rb"(?i)\b(?:sk-[a-z0-9_-]{20,}|gh[pours]_[a-z0-9]{20,}|github_pat_[a-z0-9_]{18,})"
    rb"|-----BEGIN [^-]*PRIVATE KEY|[a-z]:[\\/]+users[\\/]|Bearer [a-z0-9_.-]{24,}"
)


def snapshot():
    """Read exact committed blobs, independently of checkout filters and staged edits."""
    def git(*args, **kwargs):
        return subprocess.check_output(
            ["git", *args], cwd=ROOT, **kwargs,
            env={**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_NO_REPLACE_OBJECTS": "1"},
        )

    commit = git("rev-parse", "--verify", "HEAD^{commit}").decode("ascii").strip()
    entries = []
    for line in git("ls-tree", "-rz", commit).rstrip(b"\0").split(b"\0"):
        meta, raw = line.split(b"\t", 1)
        mode, kind, oid = meta.split()
        name = raw.decode("utf-8")
        if (kind != b"blob" or mode not in (b"100644", b"100755")
                or "\\" in name or ":" in name or {"", ".", ".."}.intersection(name.split("/"))
                or PRIVATE_PATH.search(name)
                or (name.lower().endswith(".cmd") and name != "skills/commercegeo/Start-CommerceGEO.cmd")):
            raise ValueError(f"Refusing unsafe release entry: {name}")
        entries.append((name, int(mode, 8), oid))

    ids = b"".join(oid + b"\n" for _, _, oid in entries)
    blobs = io.BytesIO(git("cat-file", "--batch", input=ids))
    files = {}
    for name, mode, oid in entries:
        header = blobs.readline().split()
        if len(header) != 3 or header[:2] != [oid, b"blob"]:
            raise ValueError(f"Missing committed file: {name}")
        data = blobs.read(int(header[2]))
        if blobs.read(1) != b"\n" or PRIVATE_DATA.search(data):
            raise ValueError(f"Check committed file for private data: {name}")
        files[name] = mode, data
    return commit, files


def _zip(path, entries):
    # Fixed timestamps, Unix modes and stored bytes make builds independent of timezone and zlib.
    with ZipFile(path, "x") as archive:
        for name, (mode, data) in sorted(entries.items()):
            item = ZipInfo(name)
            item.create_system = 3
            item.external_attr = mode << 16
            archive.writestr(item, data)


def build(out):
    package_skill.check_path(out)
    commit, files = snapshot()
    version = re.search(rb'^__version__ = "(\d+\.\d+\.\d+)"$', files["commercegeo/__init__.py"][1], re.M)
    if not version:
        raise ValueError("Expected a committed CommerceGEO version such as 0.3.0")
    tag = "v" + version[1].decode("ascii")
    with tempfile.TemporaryDirectory() as temp:
        base = Path(temp).resolve()
        dest = base / "release"
        dest.mkdir()
        _zip(dest / f"CommerceGEO-{tag}.zip", {f"CommerceGEO/{k}": v for k, v in files.items()})
        _zip(dest / f"CommerceGEO-demo-en-zh-{tag}.zip", {
            **{k: files[f"examples/{k}"] for k in PAGES},
            "LICENSE": files["LICENSE"], "NOTICE.md": files["NOTICE.md"],
        })
        skill = base / "skill"
        for name in package_skill.FILES:
            path = skill / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(files[f"skills/commercegeo/{name}"][1])
        package_skill.package(skill, dest / f"commercegeo-skill-{tag}.zip")
        assets = {p.name: p.read_bytes() for p in dest.glob("*.zip")}
        sums = "".join(f"{hashlib.sha256(assets[k]).hexdigest()}  {k}\n" for k in sorted(assets))
        assets["SHA256SUMS.txt"] = sums.encode("ascii")

    # Refuse unrelated files and preflight all existing outputs before writing any new ones.
    out.mkdir(parents=True, exist_ok=True)
    existing = set()
    for path in out.iterdir():
        package_skill.check_path(path)
        if path.name not in assets or not path.is_file() or path.read_bytes() != assets[path.name]:
            raise FileExistsError(f"Use a clean release directory, refusing to overwrite {path}")
        existing.add(path.name)
    for name, data in assets.items():
        if name not in existing:
            with (out / name).open("xb") as file:
                file.write(data)
    return tag, commit


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", required=True, type=Path, help="Dedicated local release directory")
    args = cli.parse_args()
    try:
        tag, commit = build(args.out)
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.CalledProcessError) as exc:
        cli.error(str(exc))
    print(f"CommerceGEO {tag} at {commit} -> {args.out}")


if __name__ == "__main__":
    main()
