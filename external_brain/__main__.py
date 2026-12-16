"""Start a local desktop window. Agents connect separately over MCP stdio."""

import sys
from types import SimpleNamespace

from .desktop import serve


def main(*, demo=False):
    serve(SimpleNamespace(demo=demo or "--demo" in sys.argv, port=0, desktop=True))


if __name__ == "__main__":
    main()
