"""Portable project snapshots. Only logical records cross the desktop file picker."""

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from . import board, markdown
from . import storage as store
from .management import transaction

FORMAT = "external-brain/records/1"
LIMIT = 64 * 1024 * 1024


def snapshot(home, pid):
    with transaction(home, pid, readonly=True) as (db, project):
        rows = []
        for record in reversed(store.records(db, pid)):
            versions = store.history(db, pid, record["id"])
            if record["kind"] == "memory":
                if not record["version"]:
                    record.update(
                        version=1,
                        date=record["date"]
                        or datetime.now(timezone.utc).astimezone().date().isoformat(),
                        updated=store.now(),
                        actor="工作台",
                    )
                    versions = [record]
                elif record.get("edited"):
                    record.update(version=record["version"] + 1, updated=store.now(), actor="工作台")
                    versions.insert(0, record)
            rows.append(versions[::-1])
        return {"format": FORMAT, "name": project["name"], "records": rows}


def validate(data):
    if (
        not isinstance(data, dict)
        or data.get("format") != FORMAT
        or not isinstance(data.get("name"), str)
        or not isinstance(data.get("records"), list)
    ):
        raise ValueError("请选择 External Brain 导出的 .eb 文件")
    ids = set()
    for versions in data["records"]:
        if not isinstance(versions, list) or not versions or not isinstance(versions[0], dict):
            raise ValueError("记录格式无效")
        rid = versions[0].get("id", "")
        kind = versions[0].get("kind")
        if (
            kind not in ("item", "memory")
            or not isinstance(rid, str)
            or not re.fullmatch("I-[0-9]+" if kind == "item" else "[ML]-[0-9]+", rid)
            or rid in ids
        ):
            raise ValueError("记录编号无效或重复")
        ids.add(rid)
        keys = ("id kind title source status actor updated " + store.FIELDS[kind]).split()
        for version, row in enumerate(versions, 1):
            if (
                not isinstance(row, dict)
                or row.get("kind") != kind
                or row.get("id") != rid
                or type(row.get("version")) is not int
                or row["version"] != version
                or type(row.get("archived")) is not bool
                or any(not isinstance(row.get(k, ""), str) for k in keys)
            ):
                raise ValueError("记录历史格式无效")
            clean = {k: row.get(k, "") for k in keys}
            clean.update(archived=row["archived"], version=version)
            datetime.fromisoformat(clean["updated"])
            store.validate(clean)
            if kind == "memory":
                markdown.check_line(clean)
            elif "members" in row:
                board.validate(row["members"], row.get("event"))
                clean["members"] = row["members"]
                if "event" in row:
                    clean["event"] = row["event"]
            versions[version - 1] = clean
    return data


def write(home, pid, path):
    if path.suffix.lower() != ".eb":
        path = Path(str(path) + ".eb")
    if path.resolve().is_relative_to(home.resolve()):
        raise ValueError("请导出到应用数据目录以外的位置")
    payload = store.encode(validate(snapshot(home, pid))).encode("utf-8")
    if len(payload) > LIMIT:
        raise ValueError("导出内容超过 64 MB")
    try:
        file = path.open("xb")
    except FileExistsError:
        raise ValueError("文件已存在，请换一个文件名以保留原备份") from None
    try:
        with file:
            file.write(payload)
    except OSError:
        path.unlink(missing_ok=True)
        raise


def read(path):
    if path.suffix.lower() != ".eb" or not path.is_file():
        raise ValueError("请选择 .eb 文件")
    with path.open("rb") as file:
        raw = file.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError("导入文件超过 64 MB")
    try:
        return validate(json.loads(raw))
    except (ValueError, TypeError, KeyError, RecursionError, OverflowError) as exc:
        raise ValueError("无法读取备份，请选择完整的 External Brain .eb 文件") from exc


def merge(home, pid, data):
    """Allocate new IDs in the target. Matching titles are left untouched."""
    with transaction(home, pid) as (db, _):
        existing = store.records(db, pid)
        titles = {(r["kind"], r["title"]) for r in existing}
        ids = {}
        added = []
        for versions in data["records"]:
            row = versions[-1]
            if (row["kind"], row["title"]) in titles:
                continue
            seq = db.execute("INSERT INTO records(pid,kind) VALUES(?,?)", (pid, row["kind"])).lastrowid
            ids[row["id"]] = row["kind"][0].upper() + "-" + str(seq)
            added.append((seq, versions))
        for seq, versions in added:
            history = []
            for original in versions:
                row = {**original, "id": ids[original["id"]]}
                if row.get("replacement"):
                    if row["replacement"] not in ids or not ids[row["replacement"]].startswith("M-"):
                        raise ValueError("替代记忆缺失或同名，已取消导入，请使用空项目")
                    row["replacement"] = ids[row["replacement"]]
                history.append(row)
            current = history[-1]
            if current["kind"] == "memory":
                stored = db.notebook(pid).put(current, previous=history[:-1][::-1])
            else:
                stored = current
                db.executemany(
                    "INSERT INTO history VALUES(?,?,?)",
                    [(seq, v["version"], store.encode(v)) for v in history],
                )
            db.execute("UPDATE records SET data=? WHERE seq=?", (store.encode(stored), seq))
        return len(added)


def choose(window, modes, home, pid, action):
    with transaction(home, pid, readonly=True) as (_, project):
        name = project["name"]
    filters = ("External Brain (*.eb)",)
    if action == "export":
        safe = re.sub(r"[^\w. -]", "_", name)[:80]
        choice = window.create_file_dialog(
            modes.SAVE,
            save_filename=f"{safe}-{datetime.now(timezone.utc).astimezone():%Y%m%d-%H%M%S}.eb",
            file_types=filters,
        )
    elif action == "import":
        choice = window.create_file_dialog(modes.OPEN, file_types=filters)
    else:
        raise ValueError("无效操作")
    if not choice:
        return None
    path = Path(choice if isinstance(choice, str) else choice[0])
    if action == "export":
        write(home, pid, path)
        return "已导出项目备份"
    data = read(path)
    count = len(data["records"])
    if not window.create_confirmation_dialog(
        "导入项目", f"将「{path.name}」中的 {count} 条记录导入「{name}」？已有同名记录会跳过。"
    ):
        return None
    added = merge(home, pid, data)
    return f"已导入 {added} 条，跳过 {count - added} 条"
