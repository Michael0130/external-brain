"""Subprocess fixture for exercising older databases and migration transactions."""

import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import legacy_packages as packages

from external_brain import storage as store
from external_brain.context import active, brief, context, rank


def answer_item(db, pid, rid, version_no, decision, next_step):
    item = store.get(db, pid, rid, "item")
    if item["version"] != version_no:
        raise store.Conflict(item)
    if item["status"] != "needs":
        raise ValueError("此事项当前没有待回答的问题")
    updated = store.save(
        db,
        pid,
        "item",
        {"status": "working", "decision": decision, "next": next_step},
        rid,
        version_no,
        user=True,
    )
    return {"item": updated}


def listing(db, pid, args):
    def include(r):
        if args.status and r["status"] != args.status:
            return False
        if not args.all and (r["archived"] or (not args.status and not active(r))):
            return False
        return not getattr(args, "topic", None) or r["topic"] == args.topic

    rows = filter(include, store.records(db, pid, args.command))
    result = []
    for r, reason, _ in rank(rows, args.query):
        line, clipped = brief(r, reason)
        line["archived"] = r["archived"]
        if clipped:
            line["truncated"] = True
        result.append(line)
    return result


def describe(p):
    return {key: p[key] for key in ("id", "name", "version", "root", "remote")}


def dispatch(db, info, args):
    kind = args.command
    action = getattr(args, "action", "")
    if db is not None:
        db.execute("BEGIN IMMEDIATE")
    p = store.resolve(db, info) if db is not None else None
    legacy = p and (
        db.legacy
        or db.execute(
            "SELECT 1 FROM records WHERE pid=? AND kind='memory' AND instr(data,?)=0 LIMIT 1",
            (p["id"], '"fingerprint":'),
        ).fetchone()
        is not None
    )
    if kind == "doctor":
        return {
            "migration_required": bool(legacy),
            "cli": "ok",
            "database": "ready" if db is not None else "not_created",
            "git": bool(info["common"]),
            "project": describe(p) if p else None,
        }
    if legacy and action != "migrate" and kind != "project":
        raise ValueError("旧数据库，请备份后在已登记项目执行 eb memory migrate")
    if kind == "context":
        return context(db, p, args.query)
    if not p:
        raise ValueError("未登记或匹配不唯一，请核对目录。用户可用 eb project register 登记")
    pid = p["id"]
    if kind == "project":
        if action == "show":
            return {**describe(p), "package": str(db.folder)}
        store.change_project(db, pid, args.version, getattr(args, "name", None))
        if action == "unbind":
            return {"unbound": pid}
        return {**describe(store.project(db, pid)), "package": str(db.folder)}
    if action == "migrate":
        return store.migrate(db, pid)
    if action == "topic":
        return db.notebook(pid).topic(args.name)
    if action == "path":
        files = db.notebook(pid).files
        return {"index": str(files.path("MEMORY.md")), "topics": str(files.path(files.topics))}
    if action == "sync":
        return store.sync(db, pid)
    if action in ("list", "search"):
        return listing(db, pid, args)
    if action == "show":
        return store.get(db, pid, args.id, kind)
    if action == "history":
        store.get(db, pid, args.id, kind)
        return store.history(db, pid, args.id)
    if action == "forget":
        store.forget(db, pid, args.id, args.version)
        return {"forgotten": args.id}
    if action == "answer":
        return answer_item(db, pid, args.id, args.version, args.decision, args.next)
    fields = {
        k: v
        for k, v in vars(args).items()
        if v is not None and k not in ("cwd", "command", "action", "id", "version")
    }
    if action == "add" and kind == "memory" and not ("content" in fields or "summary" in fields):
        raise ValueError("请提供正文 --content")
    if not fields:
        raise ValueError("请至少提供一个修改字段")
    return store.save(db, pid, kind, fields, getattr(args, "id", ""), getattr(args, "version", None))


def run(args):
    folder = store.home()
    info = store.identify(args.cwd or Path.cwd())
    root = Path(info["root"])
    creating = getattr(args, "action", "") == "register"
    if root.is_relative_to(folder) or folder.is_relative_to(root):
        if not creating and args.command == "context":
            return context(None, None, "")
        raise ValueError("项目和本机索引目录不得重叠，可将 EXTERNAL_BRAIN_HOME 设置到独立目录")
    if creating:
        return packages.register(folder, info, args.name)
    if args.command == "project" and args.action == "rebind":
        return packages.rebind(folder, info, args.id, args.version)
    try:
        package = packages.locate(folder, info)
    except packages.AmbiguousProject:
        if args.command == "context":
            return context(None, None, "")
        raise
    if not package:
        if getattr(args, "action", "") == "migrate":
            return packages.migrate(folder, info)
        if packages.legacy_project(folder, info):
            if args.command == "doctor":
                return {"cli": "ok", "migration_required": True, "project": None, "database": "legacy"}
            raise ValueError("旧项目尚未迁移，请先执行 eb project migrate")
        if args.command == "doctor" and (root / ".eb").is_dir():
            local = packages.read_package(root / ".eb")
            return {
                **dispatch(None, info, args),
                "local": {"id": local["id"], "version": local["version"]},
            }
        return dispatch(None, info, args)
    if args.command == "project" and args.action == "migrate":
        if store.database_path(package).parent == package:
            return packages.migrate(folder, info, local=package)
        return {"package": str(package), "migrated": 0}
    db = store.connect(package)
    if db is None:
        raise ValueError("缺少 items.sqlite")
    with closing(db), db:
        return dispatch(db, info, args)


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    args = SimpleNamespace(**json.loads(sys.stdin.read()))
    try:
        result = run(args)
    except store.Conflict as exc:
        print(store.encode({"error": str(exc), "current": exc.current}), file=sys.stderr)
        return 3
    except (ValueError, OSError, sqlite3.Error) as exc:
        print(store.encode({"error": str(exc)}), file=sys.stderr)
        return 2
    print(store.encode(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
