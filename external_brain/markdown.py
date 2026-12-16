"""Project MEMORY.md facts, topic details and recovery versions."""

import hashlib
import json
import re

INDEX = "MEMORY.md"
CAP = 200
SOURCE = " · from: "
TAG = re.compile(r"\s*<!-- (M-\d+) -->\s*$")
SEED = "# Memory\n\n"


def fingerprint(record, *, detail=True):
    value = [record[k] for k in ("title", "date", "summary", "source", "body")]
    return hashlib.sha256(json.dumps(value if detail else value[:-1]).encode()).hexdigest()


def topic_file(topic, directory):
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", topic).strip(". ")[:60]
    if not name or name != topic or re.match(r"(?i)^(con|prn|aux|nul|com\d|lpt\d)(\.|$)", name):
        name = (name or "topic") + "-" + hashlib.sha256(topic.encode()).hexdigest()[:10]
        name = "_" + name
    return f"{directory}/{name}.md"


def archive(rid):
    return f".history/{rid}.json"


def is_live(record):
    return not record["archived"] and record["status"] == "active"


def check_line(record):
    for field in ("title", "summary", "source", "topic"):
        text = record[field]
        if len(text.splitlines()) != 1 or TAG.search(text):
            raise ValueError(f"{field} 必须是单行，请检查标题和正文格式，勿写入保留标记")
    if "**" in record["title"] or SOURCE in record["source"]:
        raise ValueError("标题包含 ** 或来源包含保留的来源分隔符")
    if re.search(r"<!-- /?M-\d+ -->", record["body"]):
        raise ValueError("详情包含保留的记忆标记")


def line(record):
    return (
        f"- {record['date']} — **{record['title']}** {record['summary']}"
        f"{SOURCE}{record['source']} <!-- {record['id']} -->"
    )


def parse(raw):
    text = re.sub(r"^[-*]\s+", "", raw.strip())
    fact = {}
    if dated := re.match(r"^(\d{4}-\d\d-\d\d)(?:\s*[:–—-]\s*|\s+)(.+)", text):
        fact["date"], text = dated.groups()
    if SOURCE in text:
        text, fact["source"] = text.rsplit(SOURCE, 1)
    if titled := re.match(r"^\*\*(.+?)\*\*\s+(.+)", text):
        fact["title"], text = titled.groups()
    fact["summary"] = text.strip()
    if not fact["summary"]:
        raise ValueError("MEMORY.md 有空白事实，请补全")
    return fact


def index_lines(text):
    fence = None
    for i, raw in enumerate(text.splitlines()):
        plain = raw.lstrip("\ufeff").strip()
        if fence:
            if re.fullmatch(re.escape(fence[0]) + "{" + str(len(fence)) + ",}", plain):
                fence = None
            continue
        if start := re.match(r"^(\x60{3,}|~{3,})", plain):
            fence = start[1]
            continue
        if not plain or re.match(r"^(#{1,6}(?:\s|$)|\||<!--|[\s*_=:-]+$)", plain):
            continue
        anchor = TAG.search(plain)
        rid = anchor[1] if anchor else f"L-{i + 1}"
        yield rid, i, parse(plain[: anchor.start()] if anchor else plain)


def section(text, rid):
    begin, end = f"<!-- {rid} -->", f"<!-- /{rid} -->"
    if begin not in text and end not in text:
        return None
    if text.count(begin) != 1 or text.count(end) != 1 or text.index(begin) > text.index(end):
        raise ValueError(f"{rid} 的主题文件标记不完整或重复，请先修复")
    start = text.index(begin)
    stop = text.index(end) + len(end)
    body = text[start + len(begin) : stop - len(end)]
    if re.search(r"(?m)^<!-- /?M-\d+ -->\s*$", body):
        raise ValueError(f"{rid} 的主题文件片段重叠")
    return start, stop, body.strip().replace("\r\n", "\n")


class Notebook:
    def __init__(self, files, db):
        self.db = db
        self.files = files
        self.facts = None

    def initialize(self):
        if self.files.text(INDEX) is None:
            self.files.stage(INDEX, SEED)

    def index(self):
        if self.facts is None:
            self.facts = {}
            for rid, pos, fact in index_lines(self.files.text(INDEX) or ""):
                if rid in self.facts:
                    raise ValueError(f"MEMORY.md 中 {rid} 标记重复，请核对")
                self.facts[rid] = (pos, fact)
        return self.facts

    def manual(self):
        for rid, (pos, fact) in self.index().items():
            if rid.startswith("L-"):
                yield {
                    "id": rid,
                    "kind": "memory",
                    "title": "手写记忆",
                    "source": INDEX,
                    "topic": "手写",
                    "body": "",
                    "date": "",
                    "status": "active",
                    "archived": False,
                    "updated": "",
                    "version": 0,
                    "replacement": "",
                    "index_line": pos + 1,
                    **fact,
                }

    def versions(self, rid):
        if self.db.compact:
            versions = [
                json.loads(row[0])
                for row in self.db.execute(
                    "SELECT data FROM history WHERE seq=? ORDER BY version DESC", (rid[2:],)
                )
            ]
        else:
            versions = json.loads(self.files.text(archive(rid)) or "[]")
        if not versions or versions[0]["id"] != rid:
            raise ValueError(f"{rid} 的恢复版本缺失，请检查项目备份")
        return versions

    def load(self, meta, *, detail=True):
        rid = meta["id"]
        if "fingerprint" not in meta:
            raise ValueError("此项目尚未迁移，请先用旧版工具迁移记忆")
        if not is_live(meta):
            return self.versions(rid)[0]
        entry = self.index().get(rid)
        if not entry:
            recovered = self.versions(rid)[0]
            record = {**meta, **recovered, "restore_needed": True}
        else:
            pos, fact = entry
            record = {**meta, **fact, "index_line": pos + 1}
        if not {"date", "source", "title"}.issubset(record):
            saved = self.versions(rid)[0]
            for key in ("date", "source", "title"):
                record.setdefault(key, saved[key])
        record["body"] = ""
        if meta["has_body"] and detail:
            block = section(self.files.text(topic_file(meta["topic"], self.files.topics)) or "", rid)
            if block is None:
                record["body"] = self.versions(rid)[0]["body"]
                record["restore_needed"] = True
            else:
                record["body"] = block[2]
        record.pop("has_body")
        full = record.pop("fingerprint")
        short = record.pop("line_hash")
        if (full if detail else short) != fingerprint(record, detail=detail):
            record["edited"] = True
        return record

    def topic(self, name):
        if not name:
            folder = self.files.path(self.files.topics)
            return sorted(
                path.stem for path in folder.glob("*.md") if path.is_file() and not path.is_symlink()
            )
        path = topic_file(name, self.files.topics)
        text = self.files.text(path)
        if text is None:
            raise ValueError("没有找到主题文件")
        return {"path": str(self.files.path(path)), "markdown": text}

    def edit_index(self, rid, value, replace_id=None):
        text = self.files.text(INDEX)
        if text is None:
            text = SEED
        lines = text.splitlines(keepends=True)
        nl = "\r\n" if "\r\n" in text else "\n"
        entry = self.index().get(replace_id or rid)
        if entry:
            pos = entry[0]
            lines[pos] = value + nl if value else ""
        elif value:
            pos = 0
            while pos < len(lines) and (
                not lines[pos].strip() or lines[pos].lstrip("\ufeff").startswith("# ")
            ):
                pos += 1
            if pos and not lines[pos - 1].endswith("\n"):
                lines[pos - 1] += nl
            lines.insert(pos, value + nl)
        self.files.stage(INDEX, "".join(lines))
        self.facts = None

    def edit_body(self, rid, topic, body):
        path = topic_file(topic, self.files.topics)
        text = self.files.text(path) or ""
        block = section(text, rid)
        nl = "\r\n" if "\r\n" in text else "\n"
        new = f"<!-- {rid} -->\n{body}\n<!-- /{rid} -->".replace("\n", nl) if body else ""
        if block:
            text = text[: block[0]] + new + text[block[1] :]
        elif new:
            if not text:
                text = "# " + topic + nl
            text += nl + new + nl
        else:
            return
        self.files.stage(path, text if text.strip() not in ("", "# " + topic) else None)

    def put(self, record, old=None, *, previous=None, replace_id=None):
        rid = record["id"]
        check_line(record)
        record["body"] = record["body"].replace("\r\n", "\n")
        for key in ("index_line", "edited", "restore_needed"):
            record.pop(key, None)
        if old is not None:
            if not self.db.compact:
                previous = self.versions(rid)
            if old["topic"] != record["topic"] and old["body"]:
                self.edit_body(rid, old["topic"], "")
        live = is_live(record)
        self.edit_index(rid, line(record) if live else "", replace_id)
        if record["body"] or (old and old["body"]):
            self.edit_body(rid, record["topic"], record["body"] if live else "")
        snapshots = [record, *(previous or [])]
        if self.db.compact:
            self.db.executemany(
                "INSERT INTO history VALUES(?,?,?)",
                ((rid[2:], v["version"], json.dumps(v, ensure_ascii=False)) for v in snapshots),
            )
        else:
            self.files.stage(archive(rid), json.dumps(snapshots, ensure_ascii=False, indent=2) + "\n")
        meta = {
            k: v for k, v in record.items() if k not in ("date", "title", "body", "summary", "source")
        }
        return {
            **meta,
            "fingerprint": fingerprint(record),
            "line_hash": fingerprint(record, detail=False),
            "has_body": bool(record["body"]),
        }

    def forget(self, record):
        rid = record["id"]
        self.edit_index(rid, "")
        if record["body"]:
            self.edit_body(rid, record["topic"], "")
        if not self.db.compact:
            self.files.stage(archive(rid), None)
