#!/usr/bin/env python3
"""Make the device's package lists from Emkay's own.

    tools/requirements.py EMKAY_CHECKOUT OUT_DIR

Writes OUT_DIR/main.txt (Emkay's requirements/browser.txt without what only
a browser needs, plus this repo's requirements/device.txt) and
OUT_DIR/nodeps.txt (Emkay's requirements/browser-nodeps.txt and this repo's
requirements/device-nodeps.txt, installed without dependencies as Emkay
does). The names left out are in
requirements/drop.txt.
"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


def norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def names(path: Path) -> set:
    out = set()
    for line in path.read_text().splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            out.add(norm(line))
    return out


def keep(path: Path, drop: set) -> list:
    """The lines of a requirements file whose package is not dropped; comments go."""
    out = []
    for line in path.read_text().splitlines():
        req = line.split("#", 1)[0].strip()
        if not req:
            continue
        m = NAME.match(req)
        if m and norm(m.group(1)) in drop:
            continue
        out.append(req)
    return out


def main(emkay: str, out_dir: str) -> None:
    emkay_req = Path(emkay) / "requirements"
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    drop = names(HERE / "requirements" / "drop.txt")
    main_lines = keep(emkay_req / "browser.txt", drop)
    main_lines += keep(HERE / "requirements" / "device.txt", set())
    (out / "main.txt").write_text("\n".join(main_lines) + "\n")
    nodeps = keep(emkay_req / "browser-nodeps.txt", drop)
    nodeps += keep(HERE / "requirements" / "device-nodeps.txt", set())
    (out / "nodeps.txt").write_text("\n".join(nodeps) + "\n")
    print(f"{len(main_lines)} packages, {len(nodeps)} without dependencies")


if __name__ == "__main__":
    main(*sys.argv[1:3])
