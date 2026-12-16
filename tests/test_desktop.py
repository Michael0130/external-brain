"""Exercise the local web UI with isolated data and a second database connection."""

import http.client
import json
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path

from external_brain import packages, storage
from external_brain.desktop import execute, server
from external_brain.sample import seed


class DesktopTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = seed(Path(tmp.name))
        self.app = server(self.folder, demo=True)
        self.addCleanup(self.app.server_close)
        threading.Thread(target=self.app.serve_forever, daemon=True).start()
        self.addCleanup(self.app.shutdown)
        self.pid = execute(self.folder, {"op": "projects"})[0]["id"]

    def post(self, body, code=200, **override):
        headers = {
            "X-EB-Key": self.app.key,
            "Content-Type": "application/json",
            "Origin": "http://" + self.app.host,
        }
        headers.update(override)
        with closing(http.client.HTTPConnection(self.app.host, timeout=4)) as client:
            client.request("POST", "/api", json.dumps({"pid": self.pid, **body}), headers)
            response = client.getresponse()
            result = json.load(response)
            self.assertEqual(response.status, code, result)
            return result

    def test_assets_and_local_boundary(self):
        for path in ("/", "/ui.js", "/ui.css"):
            with closing(http.client.HTTPConnection(self.app.host, timeout=4)) as client:
                client.request("GET", path)
                res = client.getresponse()
                self.assertEqual(res.status, 200)
                self.assertIn("no-store", res.headers["Cache-Control"])
                self.assertNotIn(b"__KEY__", res.read())
        self.post({"op": "list"}, 403, Origin="https://example.invalid")
        self.post({"op": "list"}, 403, **{"X-EB-Key": "invalid"})
        self.post({"op": "list"}, 403, Host="example.invalid")
        self.assertEqual(execute(self.folder / "empty", {"op": "projects"}), [])

    def test_progress_view_cannot_answer(self):
        rows = self.post({"op": "list"})
        item = next(r for r in rows if r["status"] == "blocked")
        request = {
            "op": "answer",
            "id": item["id"],
            "version": item["version"],
            "decision": "已由用户确认",
            "next": "回归测试",
            "remember": "导入策略",
        }
        self.post(request, 400)
        self.post(
            {
                "op": "update",
                "id": item["id"],
                "version": item["version"],
                "changes": {"decision": "跳过重复订单", "status": "working"},
            },
            400,
        )
        self.assertEqual(self.post({"op": "list"}), rows)
        other = self.post({"op": "projects"})[1]["id"]
        self.post({"op": "history", "pid": other, "id": item["id"]}, 400)
        self.assertEqual(len(self.post({"op": "history", "id": item["id"]})), item["version"])

    def test_unsupported_operations(self):
        for op in ("register", "forget", "answer", "update", "sync"):
            self.post({"op": op}, 400)
        self.assertEqual(self.post({"op": "guide"}), {"command": "external-brain-mcp", "args": []})

    def test_watch_item_writes_are_project_local(self):
        snapshot = self.post({"op": "snapshot"})
        other = self.post({"op": "projects"})[1]["id"]
        before = self.post({"op": "watch", "pid": other})
        self.assertEqual(self.post({"op": "watch"}), snapshot["revision"])
        item = next(r for r in snapshot["rows"] if r["status"] == "working")
        with closing(storage.connect(packages.by_id(self.folder, self.pid))) as db, db:
            db.execute("BEGIN IMMEDIATE")
            for progress in ("已核对样本", "已完成第一轮回归"):
                item = storage.save(
                    db, self.pid, "item", {"progress": progress}, item["id"], item["version"]
                )
        self.assertNotEqual(self.post({"op": "watch"}), snapshot["revision"])
        self.assertEqual(self.post({"op": "watch", "pid": other}), before)
        rows = self.post({"op": "history", "id": item["id"]})
        self.assertEqual([r["progress"] for r in rows[:2]], ["已完成第一轮回归", "已核对样本"])

    def test_app_data(self):
        root = self.folder.parent / "示例"
        root.mkdir()
        old = root / ".eb"
        old.mkdir()
        (old / "test").write_text("unchanged")
        row = packages.register(self.folder, storage.identify(root))
        self.assertEqual(Path(row["package"]).parent, self.folder)
        self.assertEqual(list(root.iterdir()), [old])
        self.assertEqual(list(old.iterdir()), [old / "test"])
        self.assertEqual((old / "test").read_text(), "unchanged")
        self.assertEqual({x.name for x in Path(row["package"]).iterdir()}, {"items", "memory"})

    def test_single_changes_and_conflict(self):
        for kind, body in [
            ("item", {"progress": "起步", "status": "working"}),
            ("memory", {"content": "起步"}),
        ]:
            payload = {"kind": kind, "fields": {"title": "新记录", **body}}
            result = self.post({"op": "create", **payload})
            target = {**result, "kind": kind}
            if kind == "memory":
                target["original"] = ["新记录", "起步", ""]
            updated = self.post({"op": "edit", **target, "fields": {**body, "title": "目标"}})
            self.assertEqual(updated["version"], 2)
            self.post({"op": "edit", **target, "fields": payload["fields"]}, 409)
            self.post({"op": "delete", **target}, 409)
            self.assertEqual(len(self.post({"op": "history", "id": result["id"]})), 2)
            if kind == "memory":
                target["original"][0] = "目标"
            self.post({"op": "delete", **target, **updated})
            self.post({"op": "history", "id": result["id"]}, 400)
            with closing(storage.connect(packages.by_id(self.folder, self.pid), readonly=True)) as db:
                self.assertFalse(
                    db.execute("SELECT * FROM history WHERE seq=?", (result["id"][2:],)).fetchall()
                )

    def test_remove_project_and_reconnect(self):
        rows = self.post({"op": "list"})
        before = self.post({"op": "projects"})
        target = before[0]
        self.post({"op": "remove_project", "version": target["version"] + 1}, 409)
        self.post({"op": "remove_project", "version": target["version"]})
        self.assertEqual(self.post({"op": "projects"}), before[1:])
        self.post({"op": "list"}, 400)
        info = {"root": target["root"], "common": "", "remote": ""}
        self.assertIsNone(packages.locate(self.folder, info))
        restored = packages.register(self.folder, info)
        self.assertEqual(restored["id"], self.pid)
        self.assertEqual(self.post({"op": "list"}), rows)
        self.post({"op": "remove_project", "version": target["version"]}, 409)

    def test_replacing_row_changes_revision(self):
        fields = {"title": "记录", "progress": "测试", "status": "todo"}
        payload = {"op": "create", "kind": "item", "fields": fields}
        row = self.post(payload)
        first = self.post({"op": "watch"})
        self.post({"op": "delete", "kind": "item", **row})
        self.post(payload)
        self.assertNotEqual(first, self.post({"op": "watch"}))
