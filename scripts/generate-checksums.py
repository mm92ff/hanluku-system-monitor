from __future__ import annotations

import argparse
import hashlib
from pathlib import Path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description="Create SHA-256 release checksums.")
    parser.add_argument("patterns", nargs="+", help="Artifact paths or glob patterns")
    parser.add_argument("--output", default="dist/SHA256SUMS.txt")
    args = parser.parse_args()

    artifacts: set[Path] = set()
    for pattern in args.patterns:
        path = Path(pattern)
        if path.is_file():
            artifacts.add(path)
            continue
        artifacts.update(item for item in Path().glob(pattern) if item.is_file())

    if not artifacts:
        parser.error("no artifacts matched")

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        "".join(
            f"{sha256(path)}  {path.name}\n"
            for path in sorted(artifacts)
        ),
        encoding="ascii",
    )
    print(f"Wrote {len(artifacts)} checksums to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
