# Copyright (c) 2026 RiverDu
# SPDX-License-Identifier: MIT

"""供 build.bat release 将刚构建的 Windows x64 目录版封装成更新附件。"""

import hashlib
import re
import sysconfig
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from src.main import APP_DISPLAY_NAME, APP_VERSION
from src.updates import EXE_NAME, UPDATE_HELPER, package_filename


def main():
    tag = APP_VERSION.lower()
    if sysconfig.get_platform() != "win-amd64" or not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
        raise SystemExit("Release builds require Windows x64 and a vx.x.x version.")
    dist = Path(__file__).resolve().parent / "dist"
    app = dist / APP_DISPLAY_NAME
    for required in (EXE_NAME, UPDATE_HELPER, "_internal/LICENSE", "_internal/assets/app.ico"):
        if not (app / required).is_file():
            raise SystemExit(f"Missing release file: {app / required}")

    target = dist / package_filename(tag)
    with TemporaryDirectory(dir=dist) as temporary:
        archive = Path(temporary) / target.name
        with ZipFile(archive, "w", ZIP_DEFLATED) as package:
            package.write(app / EXE_NAME, Path(app.name) / EXE_NAME)
            for path in sorted((app / "_internal").rglob("*")):
                package.write(path, path.relative_to(dist))
        digest = hashlib.sha256()
        with archive.open("rb") as file:
            for chunk in iter(lambda: file.read(1024 * 1024), b""):
                digest.update(chunk)
        archive.replace(target)
    print(f"[OK] {target}\nSize: {target.stat().st_size} bytes\nSHA-256: {digest.hexdigest()}")


if __name__ == "__main__":
    main()
