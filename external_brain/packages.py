"""App-owned data packages. The selected source tree is never written to."""

import hashlib
import os
import re
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from . import storage as store
from .files import checked


def location(home, path):
    key = hashlib.sha256(os.fsencode(os.path.normcase(path))).hexdigest()[:20]
    return checked(home, key + ".eb")


def read_package(path):
    if path.resolve() != path or not path.is_dir():
        raise ValueError("无效的数据目录")
    db = store.database_path(path)
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=5)) as conn:
        conn.row_factory = sqlite3.Row
        rows = [dict(r) for r in conn.execute("SELECT * FROM projects")]
    if len(rows) != 1 or not re.fullmatch(r"P-[a-f0-9]{12}", rows[0]["id"]):
        raise ValueError("项目记录不唯一")
    row = rows[0]
    if location(path.parent, row["common"] or row["root"]) != path:
        raise ValueError("数据目录与登记信息不匹配")
    return {**row, "package": str(path)}


def catalog(home):
    rows = []
    for path in home.glob("*.eb"):
        try:
            row = read_package(path)
            if row["bound"]:
                rows.append(row)
        except (ValueError, KeyError, OSError, sqlite3.Error):
            continue
    return sorted(rows, key=lambda row: row["root"])


def by_id(home, pid):
    matches = [p for p in catalog(home) if p["id"] == pid]
    if len(matches) != 1:
        raise ValueError("项目不存在或有重复副本")
    return Path(matches[0]["package"])


def locate(home, info, *, include_removed=False):
    root = Path(info["root"])
    candidates = [info["common"]] if info["common"] else [root, *root.parents]
    for key in candidates:
        target = location(home, key)
        if target.exists():
            row = read_package(target)
            if not store.matches(row, info):
                raise ValueError("项目身份已变化，已停止读取")
            return target if row["bound"] or include_removed else None
    return None


def check_root(home, info):
    root = Path(info["root"])
    if root.is_relative_to(home) or home.is_relative_to(root):
        raise ValueError("项目和应用数据目录不得重叠")
    if not root.name or ".eb" in (part.lower() for part in root.parts):
        raise ValueError("请选择项目根目录，不要选择 .eb 目录")


def check_overlap(rows, info):
    if info["common"]:
        return
    root = Path(info["root"])
    for row in rows:
        other = Path(row["root"])
        if (
            row["bound"]
            and not row["common"]
            and (root.is_relative_to(other) or other.is_relative_to(root))
        ):
            raise ValueError("普通目录与已登记范围重叠，请先解绑原目录")


def register(home, info, name=None):
    check_root(home, info)
    existing = locate(home, info, include_removed=True)
    if existing:
        row = read_package(existing)
        if not row["bound"]:
            check_overlap(catalog(home), info)
            with closing(store.connect(existing)) as db, db:
                db.execute("BEGIN IMMEDIATE")
                db.execute(
                    "UPDATE projects SET bound=1, version=version+1 WHERE id=? AND bound=0",
                    (row["id"],),
                )
            row = read_package(existing)
        return row
    target = location(home, info["common"] or info["root"])
    check_overlap(catalog(home), info)
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=home, prefix="init-") as stage:
        package = Path(stage) / "new"
        package.mkdir(mode=0o700)
        with closing(store.connect(package, create=True)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            store.register(db, info, name or Path(info["root"]).name)
        try:
            package.rename(target)
        except OSError:
            if not target.is_dir():
                raise
        row = read_package(target)
        if not store.matches(row, info):
            raise ValueError("此位置已有其他项目")
        return row
