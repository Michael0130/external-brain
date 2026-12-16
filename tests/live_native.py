"""Check the real desktop bridge, mocking only system file selection and confirmation."""

import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import webview

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from external_brain.__main__ import main


def verify(path):
    create = webview.create_window
    start = webview.start
    jobs = []
    results = []

    def window(*args, **kwargs):
        panel = create(*args, hidden=True, **kwargs)

        def until(js):
            for _ in range(160):
                if panel.evaluate_js(js):
                    return
                time.sleep(0.05)
            raise AssertionError((js, panel.evaluate_js("document.body.innerText")))

        def click(action):
            panel.evaluate_js(f"document.querySelector('[data-a={action}]').click()")

        def loaded():
            try:
                until(
                    "!!document.querySelector('[data-a=projects]') && !!window.pywebview?.api?.transfer"
                )
                click("projects")
                click("export")
                until("document.querySelector('output').textContent.includes('已导出')")
                assert path.is_file()
                click("projects")
                panel.evaluate_js("document.querySelectorAll('[data-a=project]')[1].click()")
                until("document.querySelector('#project').innerText.includes('拾光笔记')")
                click("projects")
                click("import")
                until("document.querySelector('output').textContent.includes('已导入 16 条')")
                until("document.querySelector('#list').innerText.includes('修复重复导入')")
                results.append(True)
            finally:
                panel.destroy()

        jobs.append(loaded)
        return panel

    def launch(**kwargs):
        return start(jobs[0], **kwargs)

    with (
        patch.object(webview, "create_window", window),
        patch.object(webview, "start", launch),
        patch.object(webview.Window, "create_file_dialog", return_value=(str(path),)) as picker,
        patch.object(webview.Window, "create_confirmation_dialog", return_value=True) as confirm,
    ):
        main(demo=True)
        assert [c.args[0] for c in picker.call_args_list] == [
            webview.FileDialog.SAVE,
            webview.FileDialog.OPEN,
        ]
        confirm.assert_called_once()
    assert results == [True]
    print("Native project transfer PASS")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        verify(Path(tmp) / "备份.eb")
