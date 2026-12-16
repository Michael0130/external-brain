"""Project boundaries, versioned records and transactions for the desktop and MCP server."""

import json
import os
import re
import sqlite3
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from .files import PENDING, Database, checked
from .markdown import INDEX

STATUS = {
    "todo": "待办",
    "working": "进行中",
    "blocked": "受阻",
    "needs": "受阻",
    "waiting": "受阻",
    "done": "已完成",
    "cancelled": "已取消",
}
FIELDS = {
    "item": "owner progress next acceptance question options waiting resume evidence decision",
    "memory": "topic date summary body replacement",
}
STATES = {"item": STATUS, "memory": ["active", "expired", "replaced"]}


def item_status(status):
    return {"needs": "blocked", "waiting": "blocked"}.get(status, status)


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def home():
    base = Path.home() / ".local/share"
    if sys.platform == "darwin":
        base = Path.home() / "Library/Application Support"
    elif os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local")
    default = base / "ExternalBrain" / "data"
    path = Path(os.environ.get("EXTERNAL_BRAIN_HOME") or default)
    if not path.is_absolute():
        raise ValueError("EXTERNAL_BRAIN_HOME 必须为绝对路径")
    return path.resolve()


def database_path(folder):
    old = checked(folder, "items.sqlite")
    current = checked(folder, "items/items.sqlite")
    if old.exists() and current.exists():
        raise ValueError("项目存在两份数据库，请核对后保留一份")
    return old if old.exists() else current


def connect(folder, *, create=False, git_ignore=False, readonly=False):
    folder = folder.resolve()
    path = database_path(folder)
    if not create and not path.is_file():
        return None
    if create:
        for directory in ("items", "memory"):
            child = checked(folder, directory)
            child.mkdir(mode=0o700, parents=True, exist_ok=True)
            if not git_ignore:
                continue
            with checked(child, ".gitignore").open("x", encoding="utf8") as ignore:
                ignore.write("*\n")
    db = sqlite3.connect(
        path.as_uri() + "?mode=ro" if readonly else path, uri=readonly, timeout=10, factory=Database
    )
    db.readonly = readonly
    db.folder = folder
    db.compact = path.parent != folder
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA secure_delete=ON")
    db.execute("PRAGMA foreign_keys=ON")
    version = db.execute("PRAGMA user_version").fetchone()[0]
    db.legacy = version == 1
    if version > 2:
        db.close()
        raise ValueError("数据库版本过新，请更新 eb")
    if not version and not create:
        db.close()
        raise ValueError("数据库未初始化，请先登记项目")
    if not version:
        db.executescript(f"""
        BEGIN IMMEDIATE;
        CREATE TABLE IF NOT EXISTS projects (
          id TEXT PRIMARY KEY, name TEXT, root TEXT, common TEXT, remote TEXT,
          bound INTEGER, version INTEGER);
        CREATE TABLE IF NOT EXISTS records (
          seq INTEGER PRIMARY KEY AUTOINCREMENT, pid TEXT REFERENCES projects,
          kind TEXT, data TEXT);
        CREATE INDEX IF NOT EXISTS scope ON records(pid,kind);
        CREATE TABLE IF NOT EXISTS history (
          seq INTEGER REFERENCES records ON DELETE CASCADE, version INTEGER,
          data TEXT, PRIMARY KEY(seq,version));
        {PENDING};
        PRAGMA user_version=2;
        COMMIT;
        """)
    return db


def remote_id(url):
    # Never retain userinfo, queries or fragments. Local paths are not remote IDs.
    if "://" not in url:
        match = re.fullmatch(r"(?:[^@/]+@)?([^:/]+):(.+)", url)
        if not match or len(match[1]) < 2:
            return ""
        url = f"ssh://{match[1]}/{match[2]}"
    try:
        parts = urlsplit(url)
        if not parts.hostname or parts.scheme not in ("http", "https", "ssh", "git"):
            return ""
        port = parts.port
        suffix = f":{port}" if port and port not in (22, 80, 443) else ""
        path = parts.path.strip("/").removesuffix(".git")
        if "@" in path or ":" in path:
            return ""
        return parts.hostname + suffix + "/" + path
    except ValueError:
        return ""


def identify(path):
    p = Path(path).resolve()
    if not p.is_dir():
        raise ValueError("请选择存在的本机目录")
    # Ignore inherited repo selectors such as GIT_DIR, but respect isolated Git settings.
    config = {"GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM", "GIT_CEILING_DIRECTORIES"}
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") or k in config}
    env.update(GIT_OPTIONAL_LOCKS="0", LC_ALL="C", LANGUAGE="C")

    def git(*args):
        try:
            result = subprocess.run(
                ["git", "-C", str(p), *args],
                env=env,
                encoding="utf-8",
                stdin=subprocess.DEVNULL,
                capture_output=True,
                check=False,
                timeout=6,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
        except (OSError, subprocess.TimeoutExpired, UnicodeError):
            raise ValueError("无法运行 Git，已停止识别") from None
        if not result.returncode:
            return result.stdout.strip()
        if args[0] == "config" and result.returncode == 1:
            return ""
        if args[-1] == "--show-toplevel" and "not a git repository (or any" in result.stderr:
            return ""
        raise ValueError("无法确定 Git 工作区，请检查目录与权限")

    root = git("rev-parse", "--show-toplevel")
    if not root:
        if (p / ".git").exists():
            raise ValueError("无法确定 Git 工作区，请检查目录与权限")
        return {"root": str(p), "common": "", "remote": ""}
    common = git("rev-parse", "--path-format=absolute", "--git-common-dir")
    if not common:
        raise ValueError("无法确定 Git 公共目录")
    return {
        "root": str(Path(root).resolve()),
        "common": str(Path(common).resolve()),
        "remote": remote_id(git("config", "--local", "--get", "remote.origin.url")),
    }


def projects(db):
    return [dict(r) for r in db.execute("SELECT * FROM projects WHERE bound=1 ORDER BY rowid")]


def project(db, pid):
    row = db.execute("SELECT * FROM projects WHERE id=? AND bound=1", (pid,)).fetchone()
    if not row:
        raise ValueError("项目未登记或已解绑")
    return dict(row)


def matches(p, info):
    if info["common"]:
        return (
            bool(p["common"])
            and Path(p["common"]) == Path(info["common"])
            and p["remote"] == info["remote"]
        )
    return not p["common"] and Path(info["root"]).is_relative_to(p["root"])


def resolve(db, info):
    found = [p for p in projects(db) if matches(p, info)]
    return found[0] if len(found) == 1 else None


def manifest(db, pid):
    if db.compact:
        return
    row = db.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
    info = {"format": "external-brain/1", **dict(row)}
    db.notebook(pid).files.stage("project.json", json.dumps(info, ensure_ascii=False, indent=2) + "\n")


class Conflict(ValueError):
    def __init__(self, current, message=None):
        self.current = current
        super().__init__(
            message or f"版本冲突，当前为 v{current['version']}。请对比最新内容，重新读取后合并再保存。"
        )


def register(db, info, name):
    key = info["common"] or info["root"]
    if not name.strip():
        raise ValueError("请填写项目名称")
    if not info["common"]:
        path = Path(info["root"])
        for p in projects(db):
            root = Path(p["root"])
            if (
                not p["common"]
                and root != path
                and (path.is_relative_to(root) or root.is_relative_to(path))
            ):
                raise ValueError("普通目录与已登记范围重叠，请先解绑原目录")
    for row in db.execute("SELECT * FROM projects WHERE remote=?", (info["remote"],)):
        if Path(row["common"] or row["root"]) == Path(key) and bool(row["common"]) == bool(
            info["common"]
        ):
            if row["bound"]:
                raise ValueError("该项目已登记")
            db.execute(
                "UPDATE projects SET bound=1, name=?, root=?, version=version+1 WHERE id=?",
                (name.strip(), info["root"], row["id"]),
            )
            manifest(db, row["id"])
            return row["id"]
    pid = "P-" + uuid4().hex[:12]
    db.execute(
        "INSERT INTO projects VALUES(?,?,?,?,?,1,1)",
        (pid, name.strip(), info["root"], info["common"], info["remote"]),
    )
    if not db.legacy:
        db.notebook(pid).initialize()
        manifest(db, pid)
    return pid


def change_project(db, pid, version, name=None):
    old = project(db, pid)
    if version != old["version"]:
        raise Conflict(old)
    if name is not None and not name.strip():
        raise ValueError("名称不能为空")
    db.execute(
        "UPDATE projects SET name=?, bound=?, version=version+1 WHERE id=?",
        (name.strip() if name else old["name"], name is not None, pid),
    )
    manifest(db, pid)


def records(db, pid, kind=None, *, summary_only=False):
    sql = "SELECT data FROM records WHERE pid=? AND (? IS NULL OR kind=?) ORDER BY seq DESC"
    values = [json.loads(r[0]) for r in db.execute(sql, (pid, kind, kind))]
    if kind == "item":
        return values
    notes = db.notebook(pid)
    result = []
    for r in values:
        if r["kind"] != "memory":
            result.append(r)
        elif not summary_only or (not r["archived"] and r["status"] == "active"):
            result.append(notes.load(r, detail=not summary_only))
    result.extend(notes.manual())
    return result


def get(db, pid, rid, kind=None):
    if rid.startswith("L-") and kind != "item":
        for entry in db.notebook(pid).manual():
            if entry["id"] == rid:
                return entry
        raise ValueError("未找到手写记忆，请重新读取 MEMORY.md")
    row = db.execute("SELECT data FROM records WHERE pid=? AND seq=?", (pid, rid[2:])).fetchone()
    if row:
        record = json.loads(row[0])
        if record["id"] == rid and (not kind or kind == record["kind"]):
            return db.notebook(pid).load(record) if record["kind"] == "memory" else record
    raise ValueError("当前项目无此记录")


def history(db, pid, rid):
    record = get(db, pid, rid)
    if record["kind"] == "memory":
        return db.notebook(pid).versions(rid) if record["version"] else [record]
    return [
        json.loads(row[0])
        for row in db.execute("SELECT data FROM history WHERE seq=? ORDER BY version DESC", (rid[2:],))
    ]


def validate(r):
    kind, state = r["kind"], r["status"]
    if state not in STATES[kind]:
        raise ValueError("状态无效")
    required = ["title", "source"]
    if kind == "item":
        if state in ("done", "cancelled"):
            r["next"] = ""
        if state != "needs":
            r.pop("options", None)
            r["question"] = ""
        if state != "waiting":
            r["waiting"] = r["resume"] = ""
        if state != "done":
            r["evidence"] = ""
    if kind == "memory":
        required += ["topic", "summary", "date"]
        if state == "replaced":
            required.append("replacement")
        else:
            r["replacement"] = ""
        try:
            r["date"] = date.fromisoformat(r["date"]).isoformat()
        except ValueError:
            raise ValueError("日期无效，请使用 YYYY-MM-DD") from None
    missing = [k for k in required if not r[k]]
    if missing:
        raise ValueError("缺少必填参数 " + " ".join("--" + k for k in missing))


def save(
    db,
    pid,
    kind,
    fields,
    rid="",
    version=None,
    *,
    user=False,
    syncing=False,
    replace_id=None,
    actor="MCP",
    board=None,
):
    project(db, pid)
    if kind not in FIELDS:
        raise ValueError("仅支持 item 和 memory")
    if kind == "memory" and "content" in fields:
        fields = fields.copy()
        content = fields.pop("content")
        if not isinstance(content, str) or not content.strip() or {"body", "summary"} & fields.keys():
            raise ValueError("请单独提供非空正文")
        first, _, rest = content.strip().partition("\n")
        fields.update(summary=first.strip(), body=rest.strip())
    keys = ("title source status " + FIELDS[kind]).split()
    if set(fields) - set(keys + ["archived"]):
        raise ValueError("不支持的字段")
    if not user and "decision" in fields:
        raise ValueError("不能代替用户作出决定")
    old = get(db, pid, rid, kind) if rid else None
    if old and not syncing:
        check_synced(old)
    if old and old["version"] != version:
        raise Conflict(old)
    r = old.copy() if old else dict.fromkeys(keys, "")
    if not old:
        r.update(kind=kind, version=0, status=next(iter(STATES[kind])), archived=False)
        r["source"] = actor
        if kind == "item":
            r["owner"] = actor
        if kind == "memory":
            r["topic"] = "项目记忆"
            r["date"] = datetime.now(timezone.utc).astimezone().date().isoformat()
    for key, value in fields.items():
        if key == "archived" and isinstance(value, bool):
            r[key] = value
        elif key in keys and isinstance(value, str):
            r[key] = value.strip()
        else:
            raise ValueError("字段类型错误")
    if kind == "item" and r["status"] == "needs" and (not old or old["status"] != "needs"):
        r["decision"] = ""
    validate(r)
    if kind == "memory" and r["replacement"] and (not old or r["replacement"] != old["replacement"]):
        target = get(db, pid, r["replacement"], "memory")
        if target["id"] == rid or target["archived"] or target["status"] != "active":
            raise ValueError("替代记忆必须是另一条有效记忆")
    if board is None and r == old and not syncing:
        return old
    if kind == "item":
        r.pop("event", None)
        if board is not None:
            r["members"], r["event"] = board
    if kind == "item" and not r["archived"] and r["status"] not in ("done", "cancelled"):
        for existing in records(db, pid, kind):
            if (
                existing["title"] == r["title"]
                and existing["id"] != rid
                and not existing["archived"]
                and existing["status"] not in ("done", "cancelled")
            ):
                raise ValueError("已有同名事项，请更新 " + existing["id"])
    if not old:
        seq = db.execute("INSERT INTO records(pid,kind) VALUES(?,?)", (pid, kind)).lastrowid
        rid = kind[0].upper() + "-" + str(seq)
    r.update(id=rid, version=r["version"] + 1, updated=now(), actor="用户答复" if user else actor)
    if kind == "memory":
        stored = db.notebook(pid).put(r, old, replace_id=replace_id)
    else:
        stored = r
        db.execute("INSERT INTO history VALUES(?,?,?)", (rid[2:], r["version"], encode(r)))
    db.execute("UPDATE records SET data=? WHERE seq=? AND pid=?", (encode(stored), rid[2:], pid))
    return r


def forget(db, pid, rid, version):
    old = get(db, pid, rid, "memory")
    check_synced(old)
    if old["version"] != version:
        raise Conflict(old)
    db.notebook(pid).forget(old)
    db.execute("DELETE FROM records WHERE seq=? AND pid=?", (rid[2:], pid))


def check_synced(r):
    if r.get("edited") or r.get("restore_needed") or not r["version"]:
        raise Conflict(r, "检测到 Markdown 手工改动，请在桌面端同步记忆后重新读取版本。")


def sync(db, pid):
    updated, imported = [], []
    rows = records(db, pid, "memory")
    for r in rows:
        if not r["version"]:
            values = {key: r[key] for key in ("title", "summary", "source", "topic", "date") if r[key]}
            new = save(db, pid, "memory", values, replace_id=r["id"])
            imported.append(new["id"])
    for r in rows:
        if r.get("edited") or r.get("restore_needed"):
            save(db, pid, "memory", {}, r["id"], r["version"], syncing=True)
            updated.append(r["id"])
    return {"updated": updated, "imported": imported}


def migrate(db, pid):
    if db.legacy:
        db.execute(PENDING)
        db.execute("PRAGMA user_version=2")
        db.legacy = False
    notes = db.notebook(pid)
    rows = db.execute(
        "SELECT seq,data FROM records WHERE pid=? AND kind='memory' ORDER BY seq", (pid,)
    ).fetchall()
    old = [(seq, json.loads(data)) for seq, data in rows if "fingerprint" not in json.loads(data)]
    if old and notes.files.text(INDEX) is not None:
        raise ValueError("目标 MEMORY.md 已存在，已停止以免覆盖，请先核对备份")
    notes.initialize()
    for seq, r in old:
        prior = [
            json.loads(v[0])
            for v in db.execute(
                "SELECT data FROM history WHERE seq=? AND version<? ORDER BY version DESC",
                (seq, r["version"]),
            )
        ]
        db.execute("DELETE FROM history WHERE seq=?", (seq,))
        meta = notes.put(r, previous=prior)
        db.execute("UPDATE records SET data=? WHERE seq=?", (encode(meta), seq))
    return {"migrated": len(old), "index": str(notes.files.path(INDEX))}
