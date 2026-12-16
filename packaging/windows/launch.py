"""Windows app, demo and MCP entry points share a single portable runtime."""

import contextlib
import multiprocessing
import os
import sys
from pathlib import Path


def run():
    if Path(sys.executable).stem.casefold() in ("external brain mcp", "external-brain-mcp"):
        from external_brain.mcp_server import main

        return main()
    from external_brain.__main__ import main

    return main(demo=Path(sys.executable).stem.endswith("Demo"))


if __name__ == "__main__":
    multiprocessing.freeze_support()
    with contextlib.ExitStack() as stack:
        if sys.stdout is None:
            sys.stdout = stack.enter_context(open(os.devnull, "w", encoding="utf-8"))
        if sys.stderr is None:
            sys.stderr = stack.enter_context(open(os.devnull, "w", encoding="utf-8"))
        raise SystemExit(run())
