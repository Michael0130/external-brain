"""Build offline macOS packages with uv, python-build-standalone and macospkg."""

import hashlib
import os
import plistlib
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

import tomllib

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1]
WORK = BASE / ".work/mac"
VERSION = tomllib.loads((BASE / "pyproject.toml").read_text("utf-8"))["project"]["version"]
BUNDLE = "com.michael0130.external-brain"
ARCHES = {
    "arm64": ("aarch64", 0x100000C, "f0a7fa7decc75df2b1a789329a44f657c4a15c0a683f197ce46a5cb621bc6ef4"),
    "x86_64": ("x86_64", 0x1000007, "c56c2dfe3fb5569430f4eabcff1fc1334c66db708bf17c103eef3dd237f3e3ab"),
}


def runtime(arch, contents):
    target, _, expected = ARCHES[arch]
    archive = WORK / f"{arch}.tar.gz"
    if not archive.exists():
        url = (
            "https://releases.astral.sh/github/python-build-standalone/releases/download/20260610/"
            f"cpython-3.12.13%2B20260610-{target}-apple-darwin-install_only_stripped.tar.gz"
        )
        urllib.request.urlretrieve(url, archive)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != expected:
        raise ValueError(f"Incorrect runtime digest for {archive}")
    with tarfile.open(archive) as tar:
        for entry in tar:
            if not entry.isfile():
                continue
            name = entry.name.removeprefix("python/")
            if name == "bin/python3.12":
                dest = contents / "MacOS/python3.12"
            elif name.startswith("licenses/"):
                dest = contents / "Resources" / name
            elif name.startswith("lib/python3.12/") or name == "lib/libpython3.12.dylib":
                if {"site-packages", "__pycache__", "ensurepip", "test"} & set(name.split("/")):
                    continue
                dest = contents / name
            else:
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            with tar.extractfile(entry) as src, dest.open("wb") as out:
                shutil.copyfileobj(src, out)


def validate(contents, cpu):
    for name in ("MacOS/python3.12", "lib/libpython3.12.dylib", "lib/python3.12/encodings/__init__.py"):
        if not (contents / name).is_file():
            raise ValueError(f"Missing {name}")
    lib = contents / "lib/python3.12/site-packages"
    for package in ("mcp", "objc", "WebKit", "Cocoa", "external_brain", "webview"):
        if not (lib / package / "__init__.py").exists():
            raise ValueError(f"Missing {package}")
    for path in [contents / "MacOS/python3.12", *contents.rglob("*.dylib"), *contents.rglob("*.so")]:
        with path.open("rb") as file:
            head = file.read(4096)
        if head[:4] == bytes.fromhex("cafebabe"):
            count = struct.unpack_from(">I", head, 4)[0]
            supported = [struct.unpack_from(">I", head, 8 + n * 20)[0] for n in range(count)]
        elif head[:4] == bytes.fromhex("cffaedfe"):
            supported = [struct.unpack_from("<I", head, 4)[0]]
        else:
            raise ValueError(f"Not Mach-O: {path}")
        if cpu not in supported:
            raise ValueError(f"Architecture mismatch: {path}")


def build(arch, wheel, folder):
    target, cpu, _ = ARCHES[arch]
    contents = folder / "root/External Brain.app/Contents"
    runtime(arch, contents)
    site = contents / "lib/python3.12/site-packages"
    deps = WORK / f"lib-{target}"
    if "--reuse-deps" not in sys.argv:
        deps = folder / "deps"
        subprocess.run(
            [
                "uv",
                "pip",
                "install",
                "--target",
                str(deps),
                "--python-platform",
                target + "-apple-darwin",
                "--python-version",
                "3.12",
                "--link-mode",
                "copy",
                "--only-binary",
                "cryptography",
                f"external-brain[desktop] @ {wheel.as_uri()}",
            ],
            check=True,
            cwd=BASE,
            env={**os.environ, "MACOSX_DEPLOYMENT_TARGET": "13.0"},
        )
    skip = shutil.ignore_patterns(
        "bin",
        ".lock",
        ".gitignore",
        "direct_url.json",
        "uv_cache.json",
        "*.pyc",
        "__pycache__",
        "*.dll",
        "*.jar",
        "external_brain",
        "external_brain-*.dist-info",
    )
    shutil.copytree(deps, site, ignore=skip)
    with zipfile.ZipFile(wheel) as package:
        package.extractall(site)
    info = {
        "CFBundleName": "External Brain",
        "CFBundleDisplayName": "External Brain",
        "CFBundleExecutable": "External Brain",
        "CFBundleIdentifier": BUNDLE,
        "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": VERSION,
        "CFBundleVersion": VERSION,
        "LSMinimumSystemVersion": "13.0",
        "NSHighResolutionCapable": True,
    }
    (contents / "Info.plist").write_bytes(plistlib.dumps(info))
    for src, name in (("desktop.sh", "External Brain"), ("mcp.sh", "external-brain-mcp")):
        shutil.copyfile(HERE / src, contents / "MacOS" / name)
    for path in (contents / "MacOS").iterdir():
        path.chmod(0o755)
    validate(contents, cpu)
    out = BASE / f"dist/External-Brain-{VERSION}-macos-{arch}.pkg"
    out.parent.mkdir(exist_ok=True)
    subprocess.run(
        [
            "macospkg",
            "build",
            str(folder / "root"),
            str(out),
            "--identifier",
            BUNDLE,
            "--version",
            VERSION,
            "--install-location",
            "/Applications",
            "--no-bundle-relocation",
            "--min-os-version",
            "13.0",
            "--scripts",
            str(HERE / "scripts"),
            "--executable",
            "MacOS/[^/]+$",
        ],
        check=True,
        cwd=BASE,
    )
    print(out, flush=True)


if __name__ == "__main__":
    WORK.mkdir(parents=True, exist_ok=True)
    subprocess.run(["uv", "build", "--wheel", "--out-dir", str(WORK)], check=True, cwd=BASE)
    for arch in ARCHES:
        with tempfile.TemporaryDirectory(dir=WORK) as tmp:
            build(arch, WORK / f"external_brain-{VERSION}-py3-none-any.whl", Path(tmp))
