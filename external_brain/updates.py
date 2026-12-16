"""Check a fixed GitHub release channel and stage the verified platform installer."""

import hashlib
import json
import os
import platform
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

VERSION = "0.9.1"
REPO = "Michael0130/external-brain"
GITHUB = f"https://github.com/{REPO}"
LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
LIMIT = 250 * 1024 * 1024


class Redirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        dest = urlsplit(newurl)
        if dest.scheme != "https" or dest.netloc not in {
            "github.com",
            "release-assets.githubusercontent.com",
            "objects.githubusercontent.com",
        }:
            raise ValueError("更新地址异常")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url):
    request = Request(url, headers={"User-Agent": f"External-Brain/{VERSION}"})
    return build_opener(Redirects()).open(request, timeout=15)


@dataclass(frozen=True)
class Release:
    version: str
    url: str
    digest: str
    size: int


def suffix():
    if sys.platform == "darwin":
        arch = {"arm64": "arm64", "x86_64": "x86_64"}.get(platform.machine())
        if not arch:
            raise ValueError("暂不支持该处理器")
        return f"macos-{arch}.pkg"
    return "windows-x64.msi"


def latest():
    try:
        with fetch(LATEST) as response:
            data = json.loads(response.read(2_000_000))
    except HTTPError as exc:
        if exc.code == 404:
            raise ValueError("暂时没有可访问的公开版本") from exc
        raise
    tag = data.get("tag_name", "")
    if data.get("draft") or data.get("prerelease") or not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
        return None
    version = tag[1:]
    if tuple(map(int, version.split("."))) <= tuple(map(int, VERSION.split("."))):
        return None
    name = f"External-Brain-{version}-{suffix()}"
    url = f"{GITHUB}/releases/download/{tag}/{name}"
    for asset in data.get("assets", []):
        digest = asset.get("digest") or ""
        if (
            asset.get("name") == name
            and asset.get("browser_download_url") == url
            and asset.get("state") == "uploaded"
            and re.fullmatch("sha256:[0-9a-f]{64}", digest)
            and 0 < asset.get("size", 0) <= LIMIT
        ):
            return Release(version, url, digest[7:], asset["size"])
    raise ValueError("新版本暂缺适用于本机的可验证安装包")


def stage(release):
    folder = Path(tempfile.mkdtemp(prefix="external-brain-update-"))
    path = folder / ("update.pkg" if sys.platform == "darwin" else "update.msi")
    try:
        digest = hashlib.sha256()
        total = 0
        with fetch(release.url) as response, path.open("xb") as file:
            while chunk := response.read(256 * 1024):
                total += len(chunk)
                if total > release.size:
                    raise ValueError("安装包大小异常")
                digest.update(chunk)
                file.write(chunk)
        if total != release.size or digest.hexdigest() != release.digest:
            raise ValueError("安装包校验失败，已取消更新")
        return path
    except Exception:
        path.unlink(missing_ok=True)
        folder.rmdir()
        raise


def install(release):
    if sys.platform == "darwin":
        path = stage(release)
        subprocess.run(["/usr/bin/open", str(path)], check=True, timeout=10)
        return
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        raise ValueError("请使用 Windows 安装版更新")
    installer = Path(os.environ["SystemRoot"]) / "System32" / "msiexec.exe"
    path = stage(release)
    subprocess.Popen(
        [str(installer), "/i", str(path), "/passive", "/norestart"], cwd=path.parent, close_fds=True
    )
