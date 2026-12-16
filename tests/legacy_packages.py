"""Keep each project's records in its own .eb directory. Only paths are indexed centrally."""

import json
import os
import re
import shutil
import sqlite3
import tempfile
from contextlib import closing, contextmanager
from pathlib import Path
from uuid import uuid4

from external_brain import storage as store
from external_brain.files import checked


class AmbiguousProject(ValueError):
    pass


def read_package(path):
    if path.is_symlink() or path.resolve() != path or not path.is_dir():
        raise ValueError(f"{path} 不是独立的本地目录")
    database = store.database_path(path)
    if not database.is_file():
        raise ValueError(f"{path} 已存在但缺少项目文件，不会覆盖")
    expected = None
    if database.parent == path:
        info = json.loads(checked(path, "project.json").read_text("utf8"))
        if not isinstance(info, dict) or info.get("format") != "external-brain/1" or not info.get("id"):
            raise ValueError(f"{path} 的项目清单无效")
        expected = info["id"]
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True, timeout=10)) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute("SELECT * FROM projects LIMIT 2").fetchall()
        if (
            len(rows) != 1
            or not re.fullmatch(r"P-[a-f0-9]{12}", str(rows[0]["id"]))
            or (expected and rows[0]["id"] != expected)
        ):
            raise ValueError(f"{path} 的项目 ID 与数据库不一致")
        return {**dict(rows[0]), "package": str(path)}


def remember(home, path):
    row = read_package(path)
    if Path(row["root"]) != path.parent:
        raise ValueError("项目位置已变更，请核对原登记位置")
    directory = checked(home, "registry")
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = checked(directory, row["id"] + ".json")
    payload = json.dumps({"root": str(path.parent)}, ensure_ascii=False) + "\n"
    if not target.exists() or target.read_text("utf8") != payload:
        with tempfile.NamedTemporaryFile(dir=directory, delete=False, mode="w", encoding="utf8") as out:
            tmp = Path(out.name)
            out.write(payload)
        try:
            os.replace(tmp, target)
        finally:
            tmp.unlink(missing_ok=True)
    return row


def indexed(entry):
    if entry.is_symlink() or entry.resolve() != entry:
        raise ValueError("项目索引不能是链接")
    root = Path(json.loads(entry.read_text("utf8"))["root"])
    if not root.is_absolute():
        raise ValueError("项目索引中的路径无效")
    row = read_package(root / ".eb")
    if entry.stem != row["id"] or Path(row["root"]) != root:
        raise ValueError("项目路径或 ID 已变更")
    return row


def catalog(home):
    rows = []
    for entry in (home / "registry").glob("P-*.json"):
        try:
            rows.append(indexed(entry))
        except (ValueError, TypeError, KeyError, OSError, sqlite3.Error):
            # A missing external drive or a damaged project must not block other projects.
            continue
    return sorted(rows, key=lambda row: row["root"])


def by_id(home, pid):
    if not isinstance(pid, str) or not re.fullmatch(r"P-[a-f0-9]{12}", pid):
        raise ValueError("项目 ID 无效")
    return Path(indexed(home / "registry" / (pid + ".json"))["package"])


def locate(home, info):
    root = Path(info["root"])
    for parent in [root] if info["common"] else [root, *root.parents]:
        path = parent / ".eb"
        if path.exists() or path.is_symlink():
            row = read_package(path)
            if Path(row["root"]) != parent or not row["bound"] or not store.matches(row, info):
                return None
            return path
    if not info["common"]:
        return None
    # Linked worktrees keep using the first registered tree's data.
    matches = [p for p in catalog(home) if p["bound"] and store.matches(p, info)]
    if len(matches) > 1:
        raise AmbiguousProject("有多个工作树匹配，请核对项目目录")
    return Path(matches[0]["package"]) if matches else None


def legacy_project(home, info):
    if (Path(info["root"]) / ".eb").exists():
        return None
    rows = []
    for path in home.glob("*.eb"):
        if not (path / "project.json").is_file() or not (path / "items.sqlite").is_file():
            continue
        row = read_package(path)
        if store.matches(row, info):
            rows.append(row)
    if len(rows) > 1:
        raise AmbiguousProject("有重复的旧项目包，请先核对")
    if rows:
        return rows[0]
    path = home / "external-brain.sqlite"
    if not path.is_file():
        return None
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=10)) as old:
        old.row_factory = sqlite3.Row
        return store.resolve(old, info)


def check_root(home, info):
    root = Path(info["root"])
    if root.is_relative_to(home) or home.is_relative_to(root):
        raise ValueError("项目和本机索引目录不得重叠")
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


@contextmanager
def prepare(home, info, *, backup=None):
    root = Path(info["root"])
    target = root / ".eb"
    if backup is None and (target.exists() or target.is_symlink()):
        raise ValueError("项目根目录已有 .eb，未覆盖")
    with tempfile.TemporaryDirectory(dir=root, prefix=".eb-register-") as work:
        staging = Path(work) / "data"
        staging.mkdir(mode=0o700)
        yield staging, target
        current = [p for p in catalog(home) if backup is None or Path(p["package"]) != target]
        check_overlap(current, info)
        if (
            (backup is None and target.exists())
            or target.is_symlink()
            or any(p["bound"] and store.matches(p, info) for p in current)
        ):
            raise ValueError("该项目已登记或 .eb 已存在")
        if backup is not None:
            if backup.exists() or backup.is_symlink():
                raise ValueError("备份目录已存在")
            os.rename(target, backup)
        try:
            os.rename(staging, target)
        except OSError:
            if backup is not None and not target.exists():
                os.rename(backup, target)
            raise
        remember(home, target)


def register(home, info, name=None):
    check_root(home, info)
    root = Path(info["root"])
    target = root / ".eb"
    rows = catalog(home)
    active = locate(home, info)
    if active:
        if active == target and not any(p["package"] == str(active) for p in rows):
            return remember(home, active)
        raise ValueError("该项目已登记")
    check_overlap(rows, info)
    if target.exists() or target.is_symlink():
        old = read_package(target)
        if old["bound"] or not store.matches(old, info) or Path(old["root"]) != root:
            raise ValueError("已有 .eb 与目录不匹配，请核对原登记位置")
        with closing(store.connect(target)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            store.register(db, info, name if name is not None else old["name"])
        return remember(home, target)
    if legacy_project(home, info):
        raise ValueError("旧项目已存在，请先使用旧版工具迁移数据")
    with (
        prepare(home, info) as (staging, target),
        closing(store.connect(staging, create=True, git_ignore=True)) as db,
        db,
    ):
        db.execute("BEGIN IMMEDIATE")
        pid = store.register(db, info, name if name is not None else root.name)
        row = store.project(db, pid)
    return {**row, "package": str(target)}


def rebind(home, info, pid, version):
    check_root(home, info)
    path = Path(info["root"]) / ".eb"
    if not path.exists() or read_package(path)["id"] != pid:
        raise ValueError("请将原 .eb 随项目一起移动后，在新位置执行 rebind")
    rows = catalog(home)
    if any(p["id"] == pid and Path(p["package"]) != path for p in rows):
        raise ValueError("原位置仍存在同 ID 的副本，请先核对")
    others = [p for p in rows if p["id"] != pid]
    check_overlap(others, info)
    if any(p["bound"] and store.matches(p, info) for p in others):
        raise ValueError("目标已绑定另一个项目")
    with closing(store.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = dict(db.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone())
        if row["version"] != version:
            raise store.Conflict(row)
        if row["remote"] and info["remote"] != row["remote"]:
            raise ValueError("远端不一致，请核对项目")
        db.execute(
            "UPDATE projects SET root=?, common=?, remote=?, bound=1, version=version+1 WHERE id=?",
            (info["root"], info["common"], info["remote"], pid),
        )
        store.manifest(db, pid)
    return remember(home, path)


def import_memory(source, staging, db, pid):
    """Import Markdown as-is, including hand-written edits, and validate every managed snapshot."""
    index = checked(source, "MEMORY.md")
    if index.exists():
        shutil.copyfile(index, staging / "memory" / "MEMORY.md")
    topics = checked(source, "memory")
    if topics.exists():
        if any(child.is_symlink() or child.resolve() != child for child in topics.rglob("*")):
            raise ValueError("旧项目含有链接，请先核对")
        shutil.copytree(topics, staging / "memory" / "topics")
    for seq, data in db.execute("SELECT seq,data FROM records WHERE kind='memory' AND pid=?", (pid,)):
        meta = json.loads(data)
        if "fingerprint" not in meta:
            continue
        rid = f"M-{seq}"
        file = checked(source, f".history/{rid}.json")
        snapshots = json.loads(file.read_text("utf8"))
        if (
            not snapshots
            or snapshots[0]["version"] != meta["version"]
            or any(v["id"] != rid for v in snapshots)
        ):
            raise ValueError(f"{rid} 的历史版本异常，请核对备份")
        db.executemany(
            "INSERT INTO history VALUES(?,?,?)",
            ((seq, v["version"], store.encode(v)) for v in snapshots),
        )


def migrate(home, info, *, local=None):
    """Upgrade an external package, shared database or the previous local layout."""
    check_root(home, info)
    row = read_package(local) if local else legacy_project(home, info)
    if not row:
        raise ValueError("未找到待迁移的旧项目")
    package = row.pop("package", None)
    pid = row["id"]
    if local or not info["common"]:
        info = {**info, "root": row["root"]}
    check_root(home, info)
    rows = [p for p in catalog(home) if local is None or Path(p["package"]) != local]
    if any(p["id"] == pid for p in rows):
        raise ValueError("该项目已迁移。请重新登记或使用 project rebind")
    check_overlap(rows, info)
    if not re.fullmatch(r"P-[a-f0-9]{12}", pid):
        raise ValueError("旧项目 ID 无效")
    source = Path(package) if package else checked(home, Path("projects") / pid)
    database = checked(source, "items.sqlite") if package else checked(home, "external-brain.sqlite")
    backup = local.with_name(".eb-backup-" + uuid4().hex[:8]) if local else None
    with (
        prepare(home, info, backup=backup) as (staging, target),
        closing(sqlite3.connect(database, timeout=10)) as old,
        old,
        closing(store.connect(staging, create=True, git_ignore=True)) as db,
        db,
    ):
        old.row_factory = sqlite3.Row
        old.execute("BEGIN IMMEDIATE")
        current = old.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
        if not current or dict(current) != row:
            raise ValueError("原项目发生变更，请重试")
        if old.execute("PRAGMA user_version").fetchone()[0] not in (1, 2):
            raise ValueError("不支持此旧数据库版本")
        if (
            old.execute("SELECT 1 FROM sqlite_master WHERE name='pending_files'").fetchone()
            and old.execute("SELECT 1 FROM pending_files WHERE pid=?", (pid,)).fetchone()
        ):
            raise ValueError("旧版本有未完成的写入，请先使用原 CLI 恢复")
        db.execute("BEGIN IMMEDIATE")
        db.execute(
            "INSERT INTO projects VALUES(?,?,?,?,?,?,?)",
            (
                pid,
                row["name"],
                info["root"],
                info["common"],
                info["remote"],
                row["bound"],
                row["version"],
            ),
        )
        db.executemany(
            "INSERT INTO records VALUES(?,?,?,?)",
            old.execute("SELECT * FROM records WHERE pid=?", (pid,)),
        )
        db.executemany(
            "INSERT INTO history VALUES(?,?,?)",
            old.execute("SELECT h.* FROM history h JOIN records r ON h.seq=r.seq WHERE r.pid=?", (pid,)),
        )
        import_memory(source, staging, db, pid)
        result = store.migrate(db, pid)
    return {
        **result,
        "id": pid,
        "index": str(target / "memory" / "MEMORY.md"),
        "package": str(target),
        "backup": str(backup) if backup else None,
    }
