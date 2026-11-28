"""检查 River Translate 在 GitHub 上发布的最新正式版。"""

import json
import re
from urllib.request import Request, urlopen


REPOSITORY = "River-Du/River-Translate"
RELEASE_PAGE = f"https://github.com/{REPOSITORY}/releases/latest"


def parse_version(tag):
    match = re.fullmatch(r"[vV]?([0-9]+)\.([0-9]+)(?:\.([0-9]+))?", tag)
    if not match:
        raise ValueError("无法识别发行版本号")
    return tuple(map(int, match.groups(default="0")))


def get_release(endpoint):
    request = Request(
        f"https://api.github.com/repos/{REPOSITORY}/releases/{endpoint}",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "River-Translate"},
    )
    with urlopen(request, timeout=10) as response:
        return json.load(response)


def available_update(current_version):
    release = get_release("latest")
    tag = release.get("tag_name") if isinstance(release, dict) else None
    if not isinstance(tag, str):
        raise ValueError("发行信息缺少版本号")
    return tag if parse_version(tag) > parse_version(current_version) else None
