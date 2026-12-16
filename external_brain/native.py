"""Native desktop shell and system file pickers."""

import sqlite3
import sys
import threading
from contextlib import suppress
from http.client import HTTPException

from . import transfer, updates


def launch(url, home, *, demo=False):
    try:
        import webview
    except ImportError as exc:
        raise ValueError("请安装桌面依赖 pywebview 6.2.1+。") from exc

    release = None
    lock = threading.Lock()

    class Panel:
        def transfer(self, pid, action):
            if window.get_current_url() != url:
                return {"error": "请在桌面端操作"}
            if not lock.acquire(False):
                return {"error": "正在处理其他操作，请稍后重试"}
            try:
                return {"message": transfer.choose(window, webview.FileDialog, home, pid, action)}
            except ValueError as exc:
                return {"error": str(exc)}
            except (TypeError, OSError, sqlite3.Error):
                return {"error": "操作失败，请检查文件和目录权限"}
            finally:
                lock.release()

        def check(self):
            nonlocal release
            if demo or window.get_current_url() != url:
                return {}
            with lock:
                try:
                    release = updates.latest()
                    return {"version": release.version if release else None}
                except ValueError as exc:
                    return {"error": str(exc) if type(exc) is ValueError else "版本信息无效"}
                except (OSError, HTTPException, AttributeError, TypeError):
                    return {"error": "无法检查更新，请稍后重试"}

        def install(self, version):
            if window.get_current_url() != url or demo:
                return "当前窗口无法更新"
            if not lock.acquire(False):
                return "正在检查更新"
            try:
                if not release or version != release.version:
                    return "版本信息已变化，请重新检查"
                updates.install(release)
                window.destroy()
            except ValueError as exc:
                return str(exc)
            except (OSError, HTTPException, AttributeError, TypeError):
                return "更新未启动，请检查网络后重试"
            finally:
                lock.release()

    window = webview.create_window(
        "External Brain · 演示" if demo else "External Brain",
        url,
        width=1240,
        height=800,
        min_size=(650, 500),
        text_select=True,
        js_api=Panel(),
        background_color="#161719",
    )

    def ready():
        if sys.platform == "win32":
            with suppress(AttributeError, OSError):
                from webview.platforms.winforms import DwmSetWindowAttribute

                DwmSetWindowAttribute(window.native.Handle.ToInt64(), 20, 1)

    window.events.loaded += ready
    webview.start(private_mode=True)
