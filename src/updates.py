"""检查 River Translate 在 GitHub 上发布的最新正式版。"""

import json
import re
from urllib.request import Request, urlopen


REPOSITORY = "River-Du/River-Translate"
RELEASES_URL = f"https://github.com/{REPOSITORY}/releases"


def parse_version(tag):
    match = re.fullmatch(r"[vV]?([0-9]+)\.([0-9]+)(?:\.([0-9]+))?", tag)
    if not match:
        raise ValueError("无法识别发行版本号")
    return tuple(map(int, match.groups(default="0")))


def latest_update(current_version):
    """返回同一次查询中的版本和附件信息，供显示和下载共同使用。"""
    request = Request(
        f"https://api.github.com/repos/{REPOSITORY}/releases/latest",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "River-Translate"},
    )
    with urlopen(request, timeout=10) as response:
        release = json.load(response)
    tag = release.get("tag_name") if isinstance(release, dict) else None
    if not isinstance(tag, str):
        raise ValueError("发行信息缺少版本号")
    if release.get("draft") or release.get("prerelease"):
        raise ValueError("发行信息不是正式版")
    return release if parse_version(tag) > parse_version(current_version) else None
