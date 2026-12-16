"""Exercise the fixed release channel without networking or installing anything."""

import hashlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from external_brain import updates


class UpdatesTest(unittest.TestCase):
    def setUp(self):
        platform = patch.object(updates.sys, "platform", "win32")
        platform.start()
        self.addCleanup(platform.stop)
        self.payload = b"fictional payload"
        name = "External-Brain-9.1.0-windows-x64.msi"
        self.asset = {
            "name": name,
            "state": "uploaded",
            "size": len(self.payload),
            "browser_download_url": f"{updates.GITHUB}/releases/download/v9.1.0/{name}",
            "digest": "sha256:" + hashlib.sha256(self.payload).hexdigest(),
        }
        self.data = {"tag_name": "v9.1.0", "assets": [self.asset]}

    def release(self):
        with patch.object(
            updates, "fetch", return_value=io.BytesIO(json.dumps(self.data).encode())
        ) as get:
            result = updates.latest()
            get.assert_called_once_with(
                "https://api.github.com/repos/Michael0130/external-brain/releases/latest"
            )
            return result

    def test_skip(self):
        for tag in ("v0.1.0", "v" + updates.VERSION, "nightly", "v1.0.0-beta"):
            self.data["tag_name"] = tag
            self.assertIsNone(self.release())
        self.data.update(tag_name="v9.1.0", prerelease=True)
        self.assertIsNone(self.release())

    def test_private(self):
        with (
            patch.object(updates, "fetch", side_effect=HTTPError(updates.LATEST, 404, "", None, None)),
            self.assertRaisesRegex(ValueError, "公开版本"),
        ):
            updates.latest()

    def test_invalid_asset(self):
        for k, bad in [
            ("digest", ""),
            ("size", updates.LIMIT + 1),
            ("browser_download_url", "https://example.invalid/wrong.msi"),
        ]:
            with patch.dict(self.asset, {k: bad}), self.assertRaises(ValueError):
                self.release()

    def test_corruption(self):
        release = self.release()
        for data in [b"short", b"x" * len(self.payload), b"x" * (len(self.payload) + 1)]:
            with (
                patch.object(updates, "fetch", return_value=io.BytesIO(data)),
                self.assertRaises(ValueError),
            ):
                updates.stage(release)

    def test_install(self):
        release = self.release()
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(updates.tempfile, "mkdtemp", return_value=tmp),
            patch.object(updates, "fetch", return_value=io.BytesIO(self.payload)),
            patch.object(updates.sys, "frozen", True, create=True),
            patch.object(updates.sys, "platform", "win32"),
            patch.dict(os.environ, {"SystemRoot": tmp}),
            patch.object(updates.subprocess, "Popen") as run,
        ):
            updates.install(release)
            self.assertEqual((Path(tmp) / "update.msi").read_bytes(), self.payload)
            self.assertEqual(
                run.call_args.args[0],
                [
                    str(Path(tmp) / "System32" / "msiexec.exe"),
                    "/i",
                    str(Path(tmp) / "update.msi"),
                    "/passive",
                    "/norestart",
                ],
            )

    def test_mac_installer(self):
        for arch in ("arm64", "x86_64"):
            name = f"External-Brain-9.1.0-macos-{arch}.pkg"
            url = f"{updates.GITHUB}/releases/download/v9.1.0/{name}"
            with (
                tempfile.TemporaryDirectory() as tmp,
                patch.dict(self.asset, name=name, browser_download_url=url),
                patch.object(updates.sys, "platform", "darwin"),
                patch.object(updates.platform, "machine", return_value=arch),
                patch.object(updates.tempfile, "mkdtemp", return_value=tmp),
                patch.object(updates.subprocess, "run") as run,
            ):
                release = self.release()
                with patch.object(updates, "fetch", return_value=io.BytesIO(self.payload)):
                    updates.install(release)
                path = Path(tmp) / "update.pkg"
                self.assertEqual(path.read_bytes(), self.payload)
                self.assertEqual(run.call_args.args[0], ["/usr/bin/open", str(path)])
