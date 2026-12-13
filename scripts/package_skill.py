"""Build a reproducible, standalone CommerceGEO skill ZIP."""

import argparse
import hashlib
import io
from pathlib import Path
from zipfile import ZipFile, ZipInfo


SKILL = Path(__file__).resolve().parents[1] / "skills" / "commercegeo"
FILES = (
    "SKILL.md",
    "agents/openai.yaml",
    "scripts/audit.py",
    "references/input.md",
    "assets/laptop.json",
    "assets/earbuds.json",
)


def check_path(path):
    # Check parent directories too, including Windows junctions.
    if ".." in path.parts or path.resolve() != path.absolute():
        raise ValueError(f"Refusing a link or parent traversal: {path}")


def package(skill, out):
    """Write only the published skill files, returning the archive's SHA-256."""
    if out.suffix.lower() != ".zip":
        raise ValueError("Output must end in .zip")
    check_path(out)
    buffer = io.BytesIO()
    with ZipFile(buffer, "w") as archive:
        for name in FILES:
            source = skill / name
            check_path(source)
            if not source.is_file():
                raise ValueError(f"Missing required skill file: {source}")
            # ZipInfo defaults to a fixed 1980 timestamp and uncompressed data.
            entry = ZipInfo(f"commercegeo/{name}")
            entry.create_system = 3  # Unix permissions on every platform
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, source.read_bytes())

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
    args = parser.parse_args()
    try:
        digest = package(SKILL, args.out)
    except (OSError, ValueError, RuntimeError) as error:
        parser.error(str(error))
    print(f"{digest}  {args.out}")


if __name__ == "__main__":
    main()
