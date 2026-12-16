import tempfile
import unittest
from pathlib import Path

from external_brain import board, packages, storage
from external_brain.context import context


class BoardTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name).resolve()
        row = packages.register(home / "data", {"root": str(home / "repo"), "common": "", "remote": ""})
        self.pid = row["id"]
        db = storage.connect(Path(row["package"]))
        self.addCleanup(db.close)
        self.db = db
        db.execute("BEGIN IMMEDIATE")
        row = storage.save(db, self.pid, "item", {"title": "协作", "progress": "测试", "status": "todo"})
        self.rid = row["id"]
        self.post("join", "开发", "Codex")
        self.post("join", "验收", "Claude")

    def post(self, action, nick, client, **kwargs):
        return board.append(self.db, self.pid, self.rid, action, nick, client, **kwargs)

    def test_pagination_and_mentions(self):
        for i in range(65):
            self.post("message", "开发", "Codex", text=f"第{i}步，请@验收 复核" if i % 2 else f"第{i}步")
        for nick, total in [(None, 68), ("验收", 32), ("开发", 0)]:
            cursor = 0
            seen = []
            while True:
                result = board.messages(self.db, self.pid, self.rid, cursor, nick)
                self.assertLessEqual(len(result["messages"]), 30)
                self.assertGreater(result["cursor"], cursor)
                cursor = result["cursor"]
                seen.extend(m["cursor"] for m in result["messages"])
                if not result["more"]:
                    break
            self.assertEqual(seen, sorted(set(seen)))
            self.assertEqual(len(seen), total)
            self.assertEqual(cursor, 68)

    def test_limits_and_isolation(self):
        for name, client, text in [
            ("外部", "Codex", "消息"),
            ("开发", "Other", "伪造"),
            ("开发", "Codex", "@未知 Hi"),
        ]:
            with self.assertRaises(ValueError):
                self.post("message", name, client, text=text)
        item = storage.save(self.db, self.pid, "item", {"title": "其他事项", "progress": "不共享成员"})
        with self.assertRaises(ValueError):
            board.append(self.db, self.pid, item["id"], "message", "开发", "Codex", text="跨事项")
        self.assertEqual(storage.get(self.db, self.pid, self.rid)["version"], 3)

    def test_status_and_regular_edits(self):
        r = self.post("status", "开发", "Codex", state="waiting", text="联调中")
        self.assertEqual(r["status"], "working")
        r = storage.save(
            self.db,
            self.pid,
            "item",
            {"status": "blocked", "progress": "测试环境维护"},
            self.rid,
            r["version"],
            actor="工作台",
        )
        self.assertNotIn("event", r)
        self.assertEqual(len(r["members"]), 2)
        r = self.post("message", "开发", "Codex", text="已验证 @验收 请复测", state="done")
        self.assertEqual(r["status"], "blocked")
        result = context(self.db, storage.project(self.db, self.pid), "复测")
        self.assertEqual(result["item"][0]["members"], 2)
        self.assertIn("复测", result["item"][0]["latest"])
        self.assertEqual(len(board.messages(self.db, self.pid, self.rid, 0, "验收")["messages"]), 1)
