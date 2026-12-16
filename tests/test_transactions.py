"""Storage transactions and migration across independent processes."""

import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ITEM = [
    "item",
    "add",
    "--title",
    "订单导入",
    "--owner",
    "Codex",
    "--source",
    "示例需求",
    "--acceptance",
    "重复导入回归通过",
    "--next",
    "确认重复策略",
    "--progress",
    "已过滤空行",
]
NEEDS = [*ITEM, "--status", "needs", "--question", "重复订单如何处理？"]
MEM = [
    "memory",
    "add",
    "--title",
    "文件编码",
    "--topic",
    "订单",
    "--source",
    "评审",
    "--summary",
    "使用 UTF-8",
]
ANSWER = [
    "item",
    "answer",
    "I-1",
    "--version",
    "1",
    "--decision",
    "跳过重复订单",
    "--next",
    "补回归测试",
]


class TransactionTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="eb-test-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.a = self.root / "甲" / "repo"
        self.b = self.root / "乙" / "repo"
        self.sub = self.a / "子 目录"
        self.sub.mkdir(parents=True)
        self.b.mkdir(parents=True)
        self.data = self.root / "private"
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "PYTHON"))}
        self.env.update(
            EXTERNAL_BRAIN_HOME=str(self.data),
            HOME=str(self.root),
            USERPROFILE=str(self.root),
            GIT_CONFIG_NOSYSTEM="1",
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CEILING_DIRECTORIES=str(self.root),
            PYTHONUTF8="1",
        )

    def git(self, directory, *args):
        return subprocess.run(
            ["git", "-C", directory, *args],
            env=self.env,
            cwd=ROOT,
            timeout=15,
            capture_output=True,
            check=True,
            encoding="utf-8",
        ).stdout

    def init(self, directory, remote="https://example.invalid/team/shop.git"):
        self.git(directory, "init", "--quiet")
        self.git(directory, "remote", "add", "origin", remote)

    def invoke(self, *args, cwd=None, code=0):
        parts = list(args)
        opts = {"cwd": str(cwd or self.a), "command": parts.pop(0)}
        if opts["command"] in ("item", "memory", "project"):
            opts["action"] = action = parts.pop(0)
            if action in ("list", "search"):
                opts.update(status=None, all=False, query=parts.pop(0) if action == "search" else "")
            elif action == "topic":
                opts["name"] = parts.pop(0) if parts and not parts[0].startswith("--") else None
            elif action == "register":
                opts["name"] = None
            elif parts and not parts[0].startswith("--"):
                opts["id"] = parts.pop(0)
        elif opts["command"] == "context":
            opts["query"] = ""
        while parts:
            k = parts.pop(0).removeprefix("--")
            if k in ("confirm", "all", "archived", "no-archived"):
                opts[k.removeprefix("no-")] = not k.startswith("no-")
            else:
                opts[k] = int(parts.pop(0)) if k == "version" else parts.pop(0)
        proc = subprocess.run(
            [sys.executable, "tests/storage_worker.py"],
            input=json.dumps(opts),
            cwd=ROOT,
            env=self.env,
            encoding="utf-8",
            check=False,
            capture_output=True,
            timeout=20,
        )
        self.assertIn(
            proc.returncode, code if isinstance(code, tuple) else (code,), proc.stderr + proc.stdout
        )
        return proc

    def eb(self, *args, **kwargs):
        result = self.invoke(*args, **kwargs)
        return json.loads(result.stderr if result.returncode else result.stdout)

    def test_handoff(self):
        self.init(self.a)
        before = set(self.a.iterdir())
        self.assertIsNone(self.eb("context")["project"])
        self.assertFalse(self.data.exists())
        project = self.eb("project", "register", "--name", "云栖商城")
        self.assertEqual(self.eb(*NEEDS)["id"], "I-1")
        self.eb(*MEM, "--title", "导入文件编码")
        previous = self.eb("context", "--query", "继续处理导入问题", cwd=self.sub)
        self.assertEqual(previous["project"]["id"], project["id"])
        self.assertEqual(previous["item"][0]["question"], "重复订单如何处理？")
        self.assertEqual(previous["memory"][0]["summary"], "使用 UTF-8")
        self.eb(*ANSWER)
        current = self.eb("context", "--query", "继续处理导入问题", cwd=self.sub)
        item = current["item"][0]
        self.assertEqual(
            (item["id"], item["version"], item["decision"], item["next"]),
            ("I-1", 2, "跳过重复订单", "补回归测试"),
        )
        self.assertNotIn("question", item)
        self.assertEqual(len(current["memory"]), 1)
        self.eb(
            "item",
            "update",
            "I-1",
            "--version",
            "2",
            "--owner",
            "Claude Code",
            "--status",
            "done",
            "--evidence",
            "12 个样本通过",
        )
        self.assertFalse(self.eb("context")["item"])
        history = self.eb("item", "history", "I-1")
        self.assertEqual([x["version"] for x in history], [3, 2, 1])
        self.assertEqual(history[-1]["question"], "重复订单如何处理？")
        self.eb("project", "unbind", "--version", "1")
        self.assertIsNone(self.eb("context")["project"])
        self.assertEqual(set(self.a.iterdir()), before | {self.a / ".eb"})
        self.assertEqual(self.git(self.a, "status", "--porcelain"), "")
        self.assertEqual(self.eb("project", "register")["id"], project["id"])
        self.assertEqual(self.eb("item", "show", "I-1")["owner"], "Claude Code")

    def test_isolation(self):
        self.init(self.a, "https://demo:fake@example.invalid/team/a.git?x=sample")
        self.init(self.b, "git@example.invalid:team/b.git")
        a = self.eb("project", "register")
        self.assertEqual(a["remote"], "example.invalid/team/a")
        self.eb(*NEEDS)
        self.eb(*MEM)
        self.assertIsNone(self.eb("context", cwd=self.b)["project"])
        self.assertFalse(self.eb("context", cwd=self.root)["memory"])
        b = self.eb("project", "register", cwd=self.b)
        self.assertNotEqual(a["id"], b["id"])
        self.assertFalse(self.eb("context", cwd=self.b)["item"])
        self.assertFalse(self.eb("memory", "search", "编码", cwd=self.b))
        for args in (
            ["memory", "show", "M-2"],
            ["item", "history", "I-1"],
            ["memory", "update", "M-2", "--version", "1", "--summary", "覆盖"],
            [*ANSWER],
        ):
            expected = self.eb(*args, cwd=self.b, code=2)
            self.assertNotIn("UTF-8", str(expected))
        self.git(self.a, "remote", "set-url", "origin", "git@example.invalid:team/a.git")
        self.assertEqual(self.eb("project", "show")["id"], a["id"])
        self.git(self.a, "remote", "set-url", "origin", "https://example.invalid/team/b.git")
        self.assertIsNone(self.eb("context")["project"])
        self.assertEqual(self.git(self.b, "status", "--porcelain"), "")
        self.assertNotIn(b"demo:fake", (self.a / ".eb" / "items" / "items.sqlite").read_bytes())

    def test_plain_path_and_rename(self):
        self.eb("project", "register")
        self.eb("project", "rename", "--name", "新名称", "--version", "1")
        self.assertEqual(self.eb("project", "show", cwd=self.sub)["name"], "新名称")
        self.eb("project", "register", cwd=self.sub, code=2)
        self.eb("project", "unbind", "--version", "1", code=3)
        self.assertIsNone(self.eb("context", cwd=self.b)["project"])
        self.init(self.sub)
        self.assertIsNone(self.eb("context", cwd=self.sub)["project"])

    def test_answer_transaction(self):
        self.eb("project", "register")
        self.eb(*NEEDS)
        self.eb(*ANSWER)
        self.assertEqual(self.eb("memory", "list"), [])
        self.assertEqual(self.eb(*ANSWER, code=3)["current"]["version"], 2)

    def test_conditions(self):
        self.eb("project", "register")
        self.eb(*ITEM, "--status", "waiting", "--waiting", "物流服务商", "--resume", "拿到样本")
        self.eb(*ITEM, code=2)
        self.assertFalse(self.eb("item", "list", "--status", "needs"))
        self.assertEqual(self.eb("context")["item"][0]["resume"], "拿到样本")
        self.eb("item", "update", "I-1", "--version", "1", "--status", "working", "--next", "验证样本")
        self.assertNotIn("waiting", self.eb("context")["item"][0])

    def test_forget(self):
        self.eb("project", "register")
        self.eb(*MEM, "--body", "示例正文 alpha")
        self.eb("memory", "update", "M-1", "--version", "1", "--body", "示例正文 beta", "--archived")
        self.assertFalse(self.eb("context")["memory"])
        self.assertTrue(self.eb("memory", "search", "beta", "--all")[0]["archived"])
        self.eb("memory", "forget", "M-1", "--version", "1", "--confirm", code=3)
        self.eb("memory", "forget", "M-1", "--version", "2", "--confirm")
        self.assertFalse(self.eb("memory", "list", "--all"))
        self.eb("memory", "history", "M-1", code=2)
        self.eb("memory", "show", "M-1", code=2)
        db = sqlite3.connect(self.a / ".eb" / "items" / "items.sqlite")
        self.addCleanup(db.close)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM history").fetchone()[0], 0)

    def test_replacement(self):
        self.eb("project", "register")
        self.eb(*MEM)
        self.eb(*MEM, "--title", "新规定", "--summary", "UTF-8 BOM")
        self.eb(
            "memory",
            "update",
            "M-1",
            "--version",
            "1",
            "--status",
            "replaced",
            "--replacement",
            "M-1",
            code=2,
        )
        self.eb(
            "memory", "update", "M-1", "--version", "1", "--status", "replaced", "--replacement", "M-2"
        )
        self.assertEqual([r["id"] for r in self.eb("context")["memory"]], ["M-2"])
        self.eb("memory", "update", "M-2", "--version", "1", "--status", "expired")
        self.assertFalse(self.eb("context")["memory"])

    def test_two_writers(self):
        self.eb("project", "register")
        self.eb(*ITEM)

        def attempt(next_step):
            return self.invoke(
                "item", "update", "I-1", "--version", "1", "--next", next_step, code=(0, 3)
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            winner, loser = sorted(
                pool.map(attempt, ["验证样本 A", "验证样本 B"]), key=lambda p: p.returncode
            )
        self.assertEqual((winner.returncode, loser.returncode), (0, 3))
        self.assertEqual(json.loads(winner.stdout), json.loads(loser.stderr)["current"])
        self.assertEqual(self.eb("item", "history", "I-1")[0], json.loads(winner.stdout))
        self.assertEqual(self.eb("item", "show", "I-1")["version"], 2)

    def test_disclosure(self):
        self.eb("project", "register")
        self.eb(*NEEDS)
        detail = "详情专用标记" + "仅限按需读取" * 400
        for i in range(8):
            self.eb(*MEM, "--title", f"导入模板 {i}", "--summary", "规范" * 150, "--body", detail)
        output = self.invoke("context", "--query", "继续订单导入").stdout
        result = json.loads(output)
        self.assertLessEqual(len(output.strip()), 1500)
        self.assertNotIn("详情专用标记", output)
        self.assertGreater(result["omitted"]["memory"], 0)
        self.assertEqual(result["item"][0]["id"], "I-1")
        self.assertEqual(self.eb("memory", "show", result["memory"][0]["id"])["body"], detail)
        self.assertFalse(self.eb("memory", "search", "不相关的关键词"))
        self.assertEqual(len(self.eb("memory", "search", "专用标记")), 8)

    def test_minimal_fields(self):
        self.assertEqual(self.eb("doctor")["database"], "not_created")
        self.assertFalse(self.data.exists())
        self.eb("project", "register")
        self.eb("item", "add", "--title", "导入", "--progress", "正在检查")
        self.eb("item", "update", "I-1", "--version", "1", "--status", "done")
        self.eb("memory", "add", "--title", "编码", "--content", "UTF-8\n\n兼容 BOM")
        record = self.eb("memory", "show", "M-2")
        self.assertNotIn("item", record)
        self.assertEqual(record["body"], "兼容 BOM")

    def paths(self):
        info = self.eb("memory", "path")
        index = Path(info["index"])
        self.assertEqual(index, self.a / ".eb" / "memory" / "MEMORY.md")
        return index, Path(info["topics"])

    def test_markdown_changes(self):
        self.eb("project", "register")
        index, folder = self.paths()
        self.assertTrue(folder.is_dir())
        self.eb(*MEM, "--body", "首行\n末行")
        topic = folder / "订单.md"
        self.assertIn(" · from: 评审", index.read_text("utf8"))
        self.assertNotIn("首行", index.read_text("utf8"))
        self.assertIn("末行", topic.read_text("utf8"))
        topic.write_text(topic.read_text("utf8").replace("末行", "新详情"), encoding="utf8")
        index.write_text(index.read_text("utf8").replace("UTF-8", "GBK"), encoding="utf8")
        result = self.eb("context")["memory"][0]
        self.assertEqual(result["summary"], "使用 GBK")
        self.assertTrue(result["edited"])
        self.eb("memory", "update", "M-1", "--version", "1", "--summary", "stale", code=3)
        self.assertEqual(self.eb("memory", "sync")["updated"], ["M-1"])
        history = self.eb("memory", "history", "M-1")
        self.assertEqual([x["version"] for x in history], [2, 1])
        self.assertIn("新详情", history[0]["body"])
        self.assertIn("UTF-8", history[1]["summary"])
        index.write_text("# Memory\n", encoding="utf8")
        self.assertTrue(self.eb("memory", "show", "M-1")["restore_needed"])
        self.eb("memory", "sync")
        self.assertIn("使用 GBK", index.read_text("utf8"))
        self.assertFalse(self.eb("memory", "sync")["updated"])

    def test_markdown_manual_facts(self):
        self.eb("project", "register")
        index, _ = self.paths()
        text = "# Memory\r\n\r\n- 2025-03-02 — 只能导入 CSV · from: 评审\r\n~~~\r\n测试代码\r\n~~~\r\n第二条手写记忆\r\n"
        index.write_bytes(text.encode())
        self.assertEqual(len(self.eb("context")["memory"]), 2)
        self.assertEqual(self.eb("memory", "show", "L-3")["summary"], "只能导入 CSV")
        self.assertEqual(index.read_bytes(), text.encode())
        self.assertEqual(len(self.eb("memory", "sync")["imported"]), 2)
        self.assertTrue(self.eb("memory", "list")[0]["id"].startswith("M-"))
        self.assertIn("~~~\r\n测试代码\r\n~~~".encode(), index.read_bytes())
        self.assertEqual(self.eb("memory", "sync")["imported"], [])

    def test_shared_topic_and_forget(self):
        self.eb("project", "register")
        index, folder = self.paths()
        topic = folder / "订单.md"
        topic.write_text("# 手写说明\n\n保留文字\n", encoding="utf8")
        self.eb(*MEM, "--body", "第一条详情")
        self.eb(*MEM, "--title", "导入上限", "--body", "第二条详情", "--summary", "不超过五千条")
        self.assertLess(
            index.read_text("utf8").find("导入上限"), index.read_text("utf8").find("文件编码")
        )
        self.eb("memory", "update", "M-1", "--version", "1", "--topic", "新主题")
        self.assertNotIn("第一条详情", topic.read_text("utf8"))
        self.assertIn("第一条详情", (folder / "新主题.md").read_text("utf8"))
        self.eb("memory", "forget", "M-2", "--version", "1", "--confirm")
        self.assertNotIn("第二条详情", topic.read_text("utf8"))
        self.assertIn("保留文字", topic.read_text("utf8"))
        self.assertNotIn("导入上限", index.read_text("utf8"))
        self.assertFalse((index.parent / ".history/M-2.json").exists())
        self.eb("memory", "update", "M-1", "--version", "2", "--archived")
        self.assertNotIn("文件编码", index.read_text("utf8"))
        self.eb("memory", "update", "M-1", "--version", "3", "--no-archived")
        self.assertIn("文件编码", index.read_text("utf8"))
        self.assertEqual(self.eb("memory", "show", "M-1")["body"], "第一条详情")
        db = sqlite3.connect(self.a / ".eb" / "items" / "items.sqlite")
        self.addCleanup(db.close)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM pending_files").fetchone()[0], 0)
        self.assertNotIn("第一条详情", db.execute("SELECT data FROM records").fetchone()[0])

    def test_long_index(self):
        self.eb("project", "register")
        index, _ = self.paths()
        index.write_text("# Memory\n" + "\n" * 199 + "- 特有搜索词\n", encoding="utf8")
        result = self.eb("context")
        self.assertFalse(result["memory"])
        self.assertEqual(result["omitted"]["memory"], 1)
        self.assertEqual(self.eb("context", "--query", "特有搜索词")["memory"][0]["id"], "L-201")

    def test_memory_writers(self):
        self.eb("project", "register")
        self.eb(*MEM)

        def change(value):
            return self.invoke(
                "memory", "update", "M-1", "--version", "1", "--summary", value, code=(0, 3)
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = sorted(pool.map(change, ["甲", "乙"]), key=lambda p: p.returncode)
        self.assertEqual([x.returncode for x in outcomes], [0, 3])
        self.assertEqual(
            self.eb("memory", "show", "M-1")["summary"], json.loads(outcomes[0].stdout)["summary"]
        )
        self.assertEqual(len(self.eb("memory", "history", "M-1")), 2)

    def test_topic_and_index_scope(self):
        self.eb("project", "register")
        self.eb(*MEM, "--body", "可重用详情")
        self.assertEqual(self.eb("memory", "topic"), ["订单"])
        self.assertIn("可重用详情", self.eb("memory", "topic", "订单")["markdown"])
        _, folder = self.paths()
        (folder / "订单.md").write_bytes(b"\xff")
        self.assertEqual(self.eb("context")["memory"][0]["summary"], "使用 UTF-8")
        self.eb("memory", "show", "M-1", code=2)

    def test_legacy_migration(self):
        from contextlib import closing

        pid = self.eb("project", "register")["id"]
        self.eb(*NEEDS)
        index, folder = self.paths()
        old = {
            "id": "M-2",
            "version": 2,
            "title": "导入",
            "date": "2026-03-04",
            "topic": "编码",
            "summary": "新编码",
            "source": "评审",
            "body": "详情",
            "replacement": "",
            "item": "I-1",
            "kind": "memory",
            "status": "active",
            "archived": False,
            "actor": "CLI",
            "updated": "2026-03-04",
        }
        with closing(sqlite3.connect(self.a / ".eb" / "items" / "items.sqlite")) as db, db:
            db.execute("DROP TABLE pending_files")
            db.execute("PRAGMA user_version=1")
            db.execute("INSERT INTO records VALUES (2,?,'memory',?)", (pid, json.dumps(old)))
            for row in [{**old, "version": 1, "summary": "旧编码"}, old]:
                db.execute("INSERT INTO history VALUES(2,?,?)", (row["version"], json.dumps(row)))
        self.assertTrue(self.eb("doctor")["migration_required"])
        self.eb("memory", "migrate", code=2)
        self.assertEqual(index.read_text("utf8"), "# Memory\n\n")
        index.unlink()
        self.assertEqual(self.eb("memory", "migrate")["migrated"], 1)
        self.assertEqual(self.eb("memory", "migrate")["migrated"], 0)
        self.assertIn("新编码", index.read_text("utf8"))
        self.assertIn("详情", (folder / "编码.md").read_text("utf8"))
        self.assertEqual(self.eb("memory", "history", "M-2")[-1]["summary"], "旧编码")
        self.assertEqual(self.eb("item", "history", "I-1")[0]["status"], "needs")
        self.assertFalse(self.eb("doctor")["migration_required"])

    def test_separate_packages_for_same_folder_name(self):
        a = self.eb("project", "register", "--name", "示例")
        b = self.eb("project", "register", cwd=self.b)
        self.assertEqual(Path(a["package"]), self.a / ".eb")
        self.assertEqual(Path(b["package"]), self.b / ".eb")
        self.assertFalse((self.data / "external-brain.sqlite").exists())
        for project in (a, b):
            folder = Path(project["package"])
            self.assertEqual({p.name for p in folder.iterdir()}, {"items", "memory"})
            self.assertTrue((folder / "items" / "items.sqlite").is_file())
            self.assertTrue((folder / "memory" / "MEMORY.md").is_file())
        self.eb(*MEM)
        self.assertEqual(self.eb("memory", "list", cwd=self.b), [])
        self.assertEqual(set(self.a.iterdir()), {self.sub, self.a / ".eb"})
        self.assertEqual(set(self.b.iterdir()), {self.b / ".eb"})

    def test_rebind_preserves_package_and_history(self):
        a = self.eb("project", "register")
        self.eb(*NEEDS)
        self.eb(*ANSWER)
        moved = self.root / "新位置"
        self.a.rename(moved)
        self.a.mkdir()
        args = ["project", "rebind", a["id"], "--version", "1"]
        project = self.eb(*args, cwd=moved)
        self.assertEqual(Path(project["package"]), moved / ".eb")
        self.assertIsNone(self.eb("context")["project"])
        self.assertEqual(self.eb("item", "history", "I-1", cwd=moved)[1]["status"], "needs")
        self.eb(*args, cwd=moved, code=3)
        info = self.eb("project", "show", cwd=moved)
        self.assertEqual((Path(info["root"]), info["version"]), (moved, 2))

    def test_copied_package_cannot_expose_ambiguous_context(self):
        a = self.eb("project", "register")
        self.eb(*MEM)
        shutil.copytree(a["package"], self.b / ".eb")
        self.assertIsNone(self.eb("context", cwd=self.b)["project"])
        self.eb("project", "register", cwd=self.b, code=2)
        self.eb("project", "rebind", a["id"], "--version", "1", cwd=self.b, code=2)
        self.assertEqual(self.eb("context")["project"]["id"], a["id"])

    def flat_package(self):
        """Reproduce the 0.6 disk layout in this isolated fixture."""
        from contextlib import closing

        package = self.a / ".eb"
        saved = self.root / "compact"
        package.rename(saved)
        package.mkdir()
        (package / ".gitignore").write_text("*\n")
        shutil.copyfile(saved / "items" / "items.sqlite", package / "items.sqlite")
        shutil.copyfile(saved / "memory" / "MEMORY.md", package / "MEMORY.md")
        shutil.copytree(saved / "memory" / "topics", package / "memory")
        (package / ".history").mkdir()
        with closing(sqlite3.connect(package / "items.sqlite")) as db, db:
            db.row_factory = sqlite3.Row
            row = db.execute("SELECT * FROM projects").fetchone()
            (package / "project.json").write_text(
                json.dumps({"format": "external-brain/1", **dict(row)}), encoding="utf8"
            )
            for (seq,) in db.execute("SELECT seq FROM records WHERE kind='memory'"):
                snapshots = [
                    json.loads(r[0])
                    for r in db.execute(
                        "SELECT data FROM history WHERE seq=? ORDER BY version DESC", (seq,)
                    )
                ]
                (package / ".history" / f"M-{seq}.json").write_text(
                    json.dumps(snapshots), encoding="utf8"
                )
                db.execute("DELETE FROM history WHERE seq=?", (seq,))
        return package

    def test_local_upgrade(self):
        self.init(self.a)
        self.eb("project", "register")
        self.eb(*NEEDS)
        self.eb(*MEM, "--body", "原文")
        package = self.flat_package()
        self.eb("memory", "update", "M-2", "--version", "1", "--summary", "旧布局修改")
        self.eb(
            "item", "answer", "I-1", "--version", "1", "--decision", "跳过重复订单", "--next", "验证"
        )
        before = {p.relative_to(package): p.read_bytes() for p in package.rglob("*") if p.is_file()}
        result = self.eb("project", "migrate", cwd=self.sub)
        self.assertTrue(all((Path(result["backup"]) / p).read_bytes() == v for p, v in before.items()))
        self.assertEqual(self.eb("memory", "show", "M-2")["body"], "原文")
        self.assertEqual(len(self.eb("memory", "history", "M-2")), 2)
        self.assertEqual(len(self.eb("item", "history", "I-1")), 2)
        self.eb("memory", "update", "M-2", "--version", "2", "--summary", "新布局修改")
        self.assertEqual({p.name for p in package.iterdir()}, {"items", "memory"})
        self.assertFalse((package / "memory" / ".history").exists())
        self.assertEqual(self.git(self.a, "status", "--porcelain"), "")
        self.assertEqual(self.eb("project", "migrate")["migrated"], 0)

    def test_upgrade_does_not_replace_damaged_data(self):
        self.eb("project", "register")
        self.eb(*MEM)
        package = self.flat_package()
        (package / ".history" / "M-1.json").write_text("[]")
        self.eb("project", "migrate", code=2)
        self.assertTrue((package / "project.json").is_file())
        self.assertEqual(list(self.a.glob(".eb-backup-*")), [])

    def test_copy_from_previous_layout(self):
        original = self.eb("project", "register")
        self.eb(*NEEDS)
        self.eb(*MEM, "--body", "编码详情")
        package = self.flat_package()
        legacy = self.root / "legacy"
        db = legacy / "external-brain.sqlite"
        project = legacy / "projects" / original["id"]
        shutil.copytree(package, project, ignore=shutil.ignore_patterns("items.sqlite", "project.json"))
        shutil.copyfile(package / "items.sqlite", db)
        package.rename(self.root / "saved-package")
        before = db.read_bytes()
        self.env["EXTERNAL_BRAIN_HOME"] = str(legacy)
        self.assertEqual(self.eb("doctor")["database"], "legacy")
        self.eb("project", "register", code=2)
        copied = self.eb("project", "migrate")
        self.assertEqual(copied["id"], original["id"])
        self.assertEqual(self.eb("memory", "show", "M-2")["body"], "编码详情")
        self.assertEqual(self.eb("item", "history", "I-1")[0]["status"], "needs")
        self.assertEqual(self.eb("project", "migrate")["migrated"], 0)
        self.assertEqual(db.read_bytes(), before)

    def test_external_package_migration_and_index_recovery(self):
        a = self.eb("project", "register")
        self.eb(*NEEDS)
        self.eb(*MEM, "--body", "示例正文")
        self.eb("memory", "update", "M-2", "--version", "1", "--summary", "更新的结论")
        old = self.data / "repo.eb"
        self.flat_package().rename(old)
        before = {file: file.read_bytes() for file in old.rglob("*") if file.is_file()}
        self.assertTrue(self.eb("doctor")["migration_required"])
        self.eb("project", "register", code=2)
        self.assertEqual(self.eb("project", "migrate", cwd=self.sub)["id"], a["id"])
        self.assertEqual(self.eb("memory", "show", "M-2")["body"], "示例正文")
        self.assertEqual(len(self.eb("memory", "history", "M-2")), 2)
        self.assertEqual(self.eb("item", "show", "I-1")["status"], "needs")
        self.assertTrue(all(f.read_bytes() == data for f, data in before.items()))
        self.env["EXTERNAL_BRAIN_HOME"] = str(self.root / "empty-index")
        self.assertEqual(self.eb("project", "show", cwd=self.sub)["id"], a["id"])
        self.assertEqual(self.eb("project", "register")["id"], a["id"])

    def test_existing_folder_is_not_replaced(self):
        private = self.a / ".eb"
        private.mkdir()
        (private / "keep").write_text("untouched")
        self.eb("project", "register", code=2)
        self.assertEqual(list(private.iterdir()), [private / "keep"])
        self.assertEqual((private / "keep").read_text(), "untouched")

    def test_git_subdirectory_root_and_ignore(self):
        self.init(self.a)
        ignore = self.a / ".gitignore"
        ignore.write_text("build/\n")
        project = self.eb("project", "register", cwd=self.sub)
        self.assertEqual(Path(project["package"]), self.a / ".eb")
        self.eb(*MEM, "--body", "示例正文", cwd=self.sub)
        self.assertFalse((self.sub / ".eb").exists())
        self.assertEqual(ignore.read_text(), "build/\n")
        self.assertEqual(
            self.git(self.a, "status", "--porcelain", "--untracked-files=all").strip(), "?? .gitignore"
        )
        self.assertEqual(
            self.git(self.a, "check-ignore", ".eb/items/items.sqlite").strip(), ".eb/items/items.sqlite"
        )
