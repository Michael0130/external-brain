# Run from the repository root using PyInstaller.
from pathlib import Path
from PyInstaller.utils.hooks import collect_all

base = Path(SPECPATH)
root = base.parents[1]
data, binaries, hidden = collect_all("pythonnet")
a = Analysis([str(base / "launch.py")], pathex=[str(root)],
    binaries=binaries, datas=data+[(str(root / "external_brain" / "web"), "external_brain/web")],
    hiddenimports=hidden+["webview.platforms.winforms","webview.platforms.edgechromium"],
    excludes=["tkinter","PyQt5","PyQt6","PySide6","gi","wx","matplotlib"])
pyz = PYZ(a.pure)

def entry(name):
    return EXE(pyz, a.scripts, [], exclude_binaries=True, name=name, console=(name in ("External Brain MCP","external-brain-mcp")),
               icon=str(base / "icon.ico"), upx=False)

app=entry("External Brain")
demo=entry("External Brain Demo")
legacy=entry("External Brain MCP")
mcp=entry("external-brain-mcp")
bundle=COLLECT(app, demo, mcp, legacy, a.binaries, a.datas, upx=False, name="External Brain")
