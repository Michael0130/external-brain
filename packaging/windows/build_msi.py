"""Build the per-user Windows x64 package from the frozen app (CPython 3.12)."""

import msilib as m
import sys
import uuid
from msilib import schema, sequence
from pathlib import Path

import tomllib

BASE = Path(__file__).resolve().parents[2]
VERSION = tomllib.loads((BASE / "pyproject.toml").read_text("utf8"))["project"]["version"]
ROOT = BASE / ".work/pack/mcp-release/External Brain"
OUTPUT = BASE / "dist" / f"External-Brain-{VERSION}-windows-x64.msi"
FAMILY = uuid.UUID("daed3a8b-663e-4ab1-86fe-e95a3db27088")


def guid(name):
    return "{" + str(uuid.uuid5(FAMILY, name)).upper() + "}"


def build():
    if not m.AMD64 or sys.version_info[:2] != (3, 12):
        raise SystemExit("Use 64-bit CPython 3.12.")
    for name in (
        "External Brain.exe",
        "external-brain-mcp.exe",
        "External Brain MCP.exe",
        "_internal/external_brain/web/ui.js",
    ):
        if not (ROOT / name).is_file():
            raise SystemExit(f"Missing {name}")
    OUTPUT.parent.mkdir(exist_ok=True)
    db = m.init_database(str(OUTPUT), schema, "External Brain", guid(VERSION), VERSION, "External Brain")

    # Long filenames, compressed cabinet, per-user install without elevation.
    summary = db.GetSummaryInformation(1)
    summary.SetProperty(m.PID_WORDCOUNT, 10)
    summary.Persist()

    def add(table, *values):
        m.add_data(db, table, [values])

    for table in (
        "InstallExecuteSequence",
        "InstallUISequence",
        "AdminExecuteSequence",
        "AdminUISequence",
        "AdvtExecuteSequence",
    ):
        for action, condition, order in getattr(sequence, table):
            if order > 0 and not action.endswith("Dlg"):
                add(table, action, condition, order)
    add("Property", "UpgradeCode", guid("family"))
    add("Property", "SecureCustomProperties", "OLDVERSION;NEWERVERSION")
    add("Property", "ARPNOMODIFY", "1")
    add("Property", "ARPPRODUCTICON", "Brain.ico")
    add("Icon", "Brain.ico", m.Binary(str(BASE / "packaging/windows/icon.ico")))
    add("Upgrade", guid("family"), None, VERSION, None, 1, None, "OLDVERSION")
    add("Upgrade", guid("family"), VERSION, None, None, 2, None, "NEWERVERSION")
    add(
        "LaunchCondition",
        "Installed OR NOT NEWERVERSION",
        "A newer version of External Brain is installed.",
    )
    add("Directory", "TARGETDIR", None, "SourceDir")
    add("Directory", "LocalAppDataFolder", "TARGETDIR", ".")
    add("Directory", "ProgramMenuFolder", "TARGETDIR", ".")
    add("Directory", "DesktopFolder", "TARGETDIR", ".")
    add("Directory", "EBROOT", "LocalAppDataFolder", "EXTBRA~1|ExternalBrain")
    add("Directory", "APPDIR", "EBROOT", "app")
    add("Feature", "Main", None, "External Brain", None, 1, 1, "APPDIR", 0)
    dirs = {ROOT: "APPDIR"}
    cab = m.CAB("payload.cab")
    for n, path in enumerate(sorted(ROOT.rglob("*")), 1):
        parent = dirs[path.parent]
        if path.is_dir():
            dirs[path] = f"D{n}"
            add("Directory", dirs[path], parent, f"D{n}|{path.name}")
            continue
        if path.name == "External Brain Demo.exe":
            continue
        rel = path.relative_to(ROOT).as_posix()
        component = f"C{n}"
        key = f"F{n}"
        idx, _ = cab.append(str(path), path.name, key)
        ext = path.suffix[:4] if path.suffix[1:].isalnum() and path.suffix.isascii() else ""
        add("Component", component, guid(rel), parent, 256, None, key)
        add("FeatureComponents", "Main", component)
        add("File", key, component, f"EB{n}{ext}|{path.name}", path.stat().st_size, None, None, 512, idx)
        if rel == "external-brain-mcp.exe":
            # MSI owns one user PATH segment, including rollback and removal.
            add("Environment", "ExternalBrainPath", "=-Path", "[~];[APPDIR]", component)
        if rel == "External Brain.exe":
            for folder in ("ProgramMenuFolder", "DesktopFolder"):
                add(
                    "Shortcut",
                    "Open" + folder,
                    folder,
                    "EXTBRA~1|External Brain",
                    component,
                    "[#" + key + "]",
                    None,
                    "External Brain",
                    None,
                    "Brain.ico",
                    0,
                    1,
                    "APPDIR",
                )
    cab.commit(db)
    print(OUTPUT, cab.index, "files")


if __name__ == "__main__":
    build()
