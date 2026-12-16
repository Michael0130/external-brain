"""Desktop actions operate on one bound project and one version at a time."""

from contextlib import closing, contextmanager

from . import packages
from . import storage as store


@contextmanager
def transaction(home, pid, *, readonly=False):
    path = packages.by_id(home, pid)
    db = store.connect(path, readonly=readonly)
    if db is None:
        raise ValueError("项目数据库不存在")
    with closing(db), db:
        db.execute("BEGIN" if readonly else "BEGIN IMMEDIATE")
        row = store.project(db, pid)
        if db.legacy or not db.compact:
            raise ValueError("请先迁移旧版项目")
        db.notebook(pid)
        yield db, row


def apply(home, data):
    pid, op = data["pid"], data["op"]
    with transaction(home, pid) as (db, _):
        if op == "remove_project":
            store.change_project(db, pid, data["version"])
            return {}
        kind = data["kind"]
        if kind not in ("item", "memory"):
            raise ValueError("无效记录类型")
        rid, version = "", None
        manual = None
        if op in ("edit", "delete"):
            rid, version = data["id"], data["version"]
            if not isinstance(rid, str) or type(version) is not int:
                raise ValueError("缺少记录编号或版本")
            current = store.get(db, pid, rid, kind)
            if current["version"] != version:
                raise store.Conflict(current)
            if kind == "memory":
                # Handwritten rows have positional IDs. Check the original text as well.
                if data.get("original") != [current["title"], current["summary"], current["body"]]:
                    raise store.Conflict(current, "记忆已变化，请重新打开后核对")
                if not version:
                    manual = rid
            if op == "delete":
                if kind == "memory":
                    if any(r["replacement"] == rid for r in store.records(db, pid, kind)):
                        raise ValueError("其他记忆引用了这条替代记忆，暂时无法删除")
                    db.notebook(pid).forget(current)
                if not manual:
                    db.execute("DELETE FROM records WHERE pid=? AND seq=?", (pid, rid[2:]))
                return {}
        elif op != "create":
            raise ValueError("未知操作")
        fields = data["fields"]
        required = {"title", "content"} if kind == "memory" else {"title", "status", "progress"}
        if not isinstance(fields, dict) or set(fields) != required:
            raise ValueError("请核对记录字段")
        if not all(isinstance(value, str) and value.strip() for value in fields.values()):
            raise ValueError("请填写标题和内容")
        if manual:
            rid, version = "", None
        row = store.save(
            db,
            pid,
            kind,
            fields,
            rid,
            version,
            actor="工作台",
            syncing=bool(
                rid and kind == "memory" and (current.get("edited") or current.get("restore_needed"))
            ),
            replace_id=manual,
        )
        return {"id": row["id"], "version": row["version"]}
