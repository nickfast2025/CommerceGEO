"""Build a reproducible, standalone CommerceGEO skill ZIP."""

import argparse
import hashlib
import io
from pathlib import Path
from zipfile import ZipFile, ZipInfo


SKILL = Path(__file__).resolve().parents[1] / "skills" / "commercegeo"
CHAT_FILES = (
    "LICENSE", "NOTICE.md", "assets/rice.json", "scripts/ricebench.py",
    "SKILL.md",
    "scripts/audit.py",
    "scripts/compare.py",
    "scripts/intake.py",
    "scripts/workbook.py",
    "scripts/merchant.py", "scripts/history.py",
    "references/input.md",
    "assets/laptop.json",
    "assets/earbuds.json",
    "assets/variants.json", "assets/offers.json",
)
FILES = CHAT_FILES + (
    "agents/openai.yaml",
    "scripts/workbench.py",
    "web/index.html",
    "web/style.css",
    "web/app.js",
    "web/mark.svg",
    "Start-CommerceGEO.cmd",
)


def check_path(path):
    # Check parent directories too, including Windows junctions.
    if ".." in path.parts or path.resolve() != path.absolute():
        raise ValueError(f"Refusing a link or parent traversal: {path}")


def package(skill, out, *, agensi=False):
    """Write only the published skill files, returning the archive's SHA-256."""
    if out.suffix.lower() != ".zip":
        raise ValueError("Output must end in .zip")
    check_path(out)
    buffer = io.BytesIO()
    with ZipFile(buffer, "w") as archive:
        for name in CHAT_FILES if agensi else FILES:
            source = skill / name
            check_path(source)
            if not source.is_file():
                raise ValueError(f"Missing required skill file: {source}")
            # ZipInfo defaults to a fixed 1980 timestamp and uncompressed data.
            entry = ZipInfo(name if agensi else f"commercegeo/{name}")
            entry.create_system = 3  # Unix permissions on every platform
            entry.external_attr = 0o100644 << 16
            content = source.read_bytes()
            if name.endswith(".cmd"):
                content = content.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
            archive.writestr(entry, content)

    data = buffer.getvalue()
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        with out.open("xb") as file:
            file.write(data)
    except FileExistsError:
        if not out.is_file() or out.stat().st_size != len(data) or out.read_bytes() != data:
            raise FileExistsError(f"Refusing to overwrite {out}") from None
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="Destination ZIP path")
    parser.add_argument("--agensi", action="store_true",
                        help="Place SKILL.md at the ZIP root and omit local desktop UI assets")
    args = parser.parse_args()
    try:
        digest = package(SKILL, args.out, agensi=args.agensi)
    except (OSError, ValueError, RuntimeError) as error:
        parser.error(str(error))
    print(f"{digest}  {args.out}")


if __name__ == "__main__":
    main()
