"""Focused tests of identity resolution and summary sizing with synthetic metadata."""

import os
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from external_brain import storage
from external_brain.context import BUDGET, context


class CoreTest(unittest.TestCase):
    def test_worktree_resolution(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            closing(storage.connect(Path(tmp), create=True)) as db,
        ):
            root = Path(tmp) / "main"
            repo = {"root": str(root), "common": str(root / ".git"), "remote": "example.invalid/p/test"}
            pid = storage.register(db, repo, "test")
            linked = {**repo, "root": str(Path(tmp) / "linked")}
            self.assertEqual(storage.resolve(db, linked)["id"], pid)
            different = {**linked, "common": str(Path(tmp) / "different" / ".git")}
            self.assertIsNone(storage.resolve(db, different))
            db.execute(
                "INSERT INTO projects SELECT 'P-ambiguous', name, root, common, remote, bound, version FROM projects"
            )
            self.assertIsNone(storage.resolve(db, linked))

    def test_big_summary(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            closing(storage.connect(Path(tmp), create=True)) as db,
        ):
            info = {"root": str(Path(tmp) / "p"), "common": "", "remote": ""}
            project_id = storage.register(db, info, "项目")
            for i in range(300):
                storage.save(
                    db,
                    project_id,
                    "memory",
                    {
                        "title": f"订单 {i}",
                        "topic": "导入",
                        "summary": "长文本" * 300,
                        "source": "示例评审",
                        "body": "详细内容" * 500,
                    },
                )
            storage.save(
                db,
                project_id,
                "item",
                {
                    "title": "订单导入",
                    "status": "needs",
                    "owner": "Codex",
                    "question": "请决定",
                    "next": "按答复实现",
                    "acceptance": "通过测试",
                    "source": "样例",
                },
            )
            result = context(db, storage.project(db, project_id), "订单")
            self.assertLessEqual(len(storage.encode(result)), BUDGET)
            self.assertEqual(result["item"][0]["question"], "请决定")
            self.assertGreater(len(result["memory"]), 0)
            self.assertEqual(len(result["memory"]) + result["omitted"]["memory"], 300)
            self.assertNotIn("详细内容", storage.encode(result))

    def test_home(self):
        with patch.dict(os.environ, {"EXTERNAL_BRAIN_HOME": "relative"}):
            self.assertRaises(ValueError, storage.home)
        with patch.dict(os.environ), patch.object(storage.sys, "platform", "darwin"):
            os.environ.pop("EXTERNAL_BRAIN_HOME", None)
            self.assertEqual(
                storage.home(),
                (Path.home() / "Library/Application Support/ExternalBrain/data").resolve(),
            )

    def test_interrupted_publish(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            info = {"root": str(folder / "p"), "common": "", "remote": ""}
            with closing(storage.connect(folder, create=True)) as db, db:
                pid = storage.register(db, info, "example")
            with (
                closing(storage.connect(folder)) as db,
                self.assertRaisesRegex(ValueError, "待恢复"),
                patch("external_brain.files.publish", side_effect=OSError("interruption")),
                db,
            ):
                db.execute("BEGIN IMMEDIATE")
                storage.save(
                    db,
                    pid,
                    "memory",
                    {"title": "事实", "summary": "恢复内容", "topic": "导入", "source": "测试"},
                )
            with closing(storage.connect(folder)) as db, db:
                db.execute("BEGIN IMMEDIATE")
                self.assertEqual(storage.get(db, pid, "M-1")["summary"], "恢复内容")
                self.assertEqual(db.execute("SELECT COUNT(*) FROM pending_files").fetchone()[0], 0)
            self.assertIn("恢复内容", (folder / "memory" / "MEMORY.md").read_text("utf8"))

    def test_editor_race(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            info = {"root": str(folder / "p"), "common": "", "remote": ""}
            with closing(storage.connect(folder, create=True)) as db, db:
                pid = storage.register(db, info, "example")
            index = folder / "memory" / "MEMORY.md"
            with (
                closing(storage.connect(folder)) as db,
                self.assertRaisesRegex(ValueError, "编辑器"),
                db,
            ):
                db.execute("BEGIN IMMEDIATE")
                storage.save(
                    db,
                    pid,
                    "memory",
                    {"title": "事实", "summary": "CLI改动", "topic": "导入", "source": "测试"},
                )
                index.write_text("- 手动内容\n", encoding="utf8")
            self.assertEqual(index.read_text("utf8"), "- 手动内容\n")
            with closing(storage.connect(folder)) as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM records").fetchone()[0], 0)
