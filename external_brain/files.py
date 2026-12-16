"""Commit file edits with the SQLite changes, then publish by atomic replacement."""

import hashlib
import os
import re
import sqlite3
import tempfile
from pathlib import Path

PENDING = """CREATE TABLE IF NOT EXISTS pending_files(
    pid TEXT REFERENCES projects, name TEXT, original TEXT, content BLOB,
    PRIMARY KEY(pid,name))"""


def digest(data):
    return None if data is None else hashlib.sha256(data).hexdigest()


def read(path):
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def checked(root, relative):
    path = root / relative
    if not path.resolve().is_relative_to(root) or path.resolve() != path:
        raise ValueError("记忆路径包含链接或超出项目范围")
    return path


def verify(path, original, content):
    actual = read(path)
    if actual == content:
        return False
    if digest(actual) != original:
        raise ValueError(f"{path.name} 被其他编辑器修改，已暂停写入，请保留改动并核对文件")
    return True


def publish(path, original, content):
    if not verify(path, original, content):
        return
    if content is None:
        path.unlink()
        return
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        tmp = Path(out.name)
        try:
            out.write(content)
            out.flush()
            os.fsync(out.fileno())
        except BaseException:
            out.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        if verify(path, original, content):
            os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


class Files:
    """One project and one transaction. No reads of neighboring project files."""

    def __init__(self, base, pid, *, compact):
        if not re.fullmatch(r"P-[a-f0-9]{12}", pid):
            raise ValueError("无效的项目 ID")
        self.pid = pid
        self.root = checked(base, "memory") if compact else base
        self.topics = "topics" if compact else "memory"
        self.original = {}
        self.changes = {}

    def path(self, name):
        return checked(self.root, name)

    def text(self, name):
        if name in self.changes:
            return self.changes[name]
        if name not in self.original:
            self.original[name] = read(self.path(name))
        data = self.original[name]
        return data.decode("utf-8") if data is not None else None

    def stage(self, name, text):
        self.text(name)
        self.changes[name] = text

    def enqueue(self, db):
        for name, value in self.changes.items():
            content = value.encode("utf-8") if value is not None else None
            before = digest(self.original[name])
            if verify(self.path(name), before, content):
                db.execute(
                    "INSERT INTO pending_files VALUES(?,?,?,?)", (self.pid, name, before, content)
                )

    def replay(self, db):
        rows = db.execute("SELECT * FROM pending_files WHERE pid=?", (self.pid,)).fetchall()
        if not rows:
            return
        self.path(self.topics).mkdir(mode=0o700, parents=True, exist_ok=True)
        for row in rows:
            publish(self.path(row["name"]), row["original"], row["content"])
        db.execute("DELETE FROM pending_files WHERE pid=?", (self.pid,))


class Database(sqlite3.Connection):
    """MCP transactions hold the SQLite writer lock while inspecting Markdown."""

    notes = None
    legacy = False
    readonly = False

    def notebook(self, pid):
        from .markdown import Notebook

        if self.legacy:
            raise ValueError("旧项目需要先备份并迁移")
        if self.notes is None:
            files = Files(self.folder, pid, compact=self.compact)
            if self.readonly:
                if self.execute("SELECT 1 FROM pending_files LIMIT 1").fetchone():
                    raise ValueError("记忆正在写入，请稍后刷新")
            else:
                files.replay(self)
            self.notes = Notebook(files, self)
        if self.notes.files.pid != pid:
            raise ValueError("一次操作只能访问一个项目")
        return self.notes

    def __exit__(self, typ, value, trace):
        if typ or self.notes is None or not self.notes.files.changes:
            return super().__exit__(typ, value, trace)
        files = self.notes.files
        try:
            files.enqueue(self)
            self.commit()
        except BaseException:
            self.rollback()
            raise
        # A terminated process leaves a durable queue. Replaying is idempotent.
        try:
            self.execute("BEGIN IMMEDIATE")
            files.replay(self)
            self.commit()
        except (OSError, sqlite3.Error, ValueError) as exc:
            self.rollback()
            raise ValueError(
                f"变更已提交，文件待恢复。请检查目录与权限后重试读取，勿重复提交。{exc}"
            ) from exc
        return False
