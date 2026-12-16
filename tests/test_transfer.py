import json
import tempfile
import unittest
from pathlib import Path

from external_brain import packages, transfer
from external_brain.desktop import execute
from external_brain.sample import seed


class TransferTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.home = seed(root)
        self.source = packages.catalog(self.home)[0]["id"]
        path = root / "迁移后"
        path.mkdir()
        self.dest = packages.register(self.home, {"root": str(path), "common": "", "remote": ""})["id"]
        self.path = root / "示例.eb"
        transfer.write(self.home, self.source, self.path)

    def rows(self, pid):
        return execute(self.home, {"op": "list", "pid": pid})

    def test_roundtrip(self):
        original = self.rows(self.source)
        data = transfer.read(self.path)
        self.assertEqual(transfer.merge(self.home, self.dest, data), len(original))
        self.assertEqual(transfer.merge(self.home, self.dest, data), 0)
        restored = self.rows(self.dest)

        def view(rows):
            return sorted(
                (
                    r["title"],
                    r["kind"],
                    r["version"],
                    r["status"],
                    r.get("body"),
                    r.get("summary"),
                    r.get("progress"),
                )
                for r in rows
            )

        self.assertEqual(view(original), view(restored))
        for r in original:
            copy = next(c for c in restored if c["title"] == r["title"])

            def versions(pid, rid):
                return [
                    (
                        v["updated"],
                        v.get("progress"),
                        v.get("body"),
                        v["status"],
                        v.get("members"),
                        v.get("event"),
                    )
                    for v in execute(self.home, {"op": "history", "pid": pid, "id": rid})
                ]

            self.assertEqual(versions(self.source, r["id"]), versions(self.dest, copy["id"]))
        self.assertEqual(self.rows(self.source), original)

    def test_reject_invalid_or_overwrite(self):
        with self.assertRaises(ValueError):
            transfer.write(self.home, self.source, self.path)
        with self.assertRaises(ValueError):
            transfer.write(self.home, self.source, self.home / "bad.eb")
        data = transfer.read(self.path)
        data["records"][0][0]["version"] = 77
        self.path.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(ValueError):
            transfer.read(self.path)
        self.assertFalse(self.rows(self.dest))

    def test_whole_import_rolls_back(self):
        data = transfer.read(self.path)
        last = next(v[-1] for v in reversed(data["records"]) if v[-1]["kind"] == "memory")
        last.update(status="replaced", replacement="M-9999")
        with self.assertRaises(ValueError):
            transfer.merge(self.home, self.dest, data)
        self.assertEqual(self.rows(self.dest), [])
