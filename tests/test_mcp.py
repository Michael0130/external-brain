"""Check actual SDK discovery, project boundaries and handoff over stdio."""

import asyncio
import os
import sys
import tempfile
import unittest
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path

from mcp import ClientSession, StdioServerParameters, types
from mcp.client.stdio import stdio_client

from external_brain.desktop import execute

ROOT = Path(__file__).resolve().parents[1]


@asynccontextmanager
async def connect(home, project=None, roots=None):
    binary = os.environ.get("EB_MCP_BIN")
    tmp = home.parent
    env = {
        "EXTERNAL_BRAIN_HOME": str(home),
        "HOME": str(tmp),
        "USERPROFILE": str(tmp),
        "GIT_CEILING_DIRECTORIES": str(tmp),
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "PYTHONUTF8": "1",
        "EXTERNAL_BRAIN_PROJECT": str(project or ""),
    }
    params = StdioServerParameters(
        command=binary or sys.executable,
        args=[] if binary else ["-m", "external_brain.mcp_server"],
        cwd=ROOT,
        env=env,
    )

    async def give_roots(ctx):
        return types.ListRootsResult(roots=[types.Root(uri=p.as_uri()) for p in roots])

    async with (
        stdio_client(params) as streams,
        ClientSession(
            *streams,
            read_timeout_seconds=timedelta(seconds=10),
            list_roots_callback=give_roots if roots is not None else None,
            client_info=types.Implementation(name="Codex", version="test"),
        ) as session,
    ):
        result = await session.initialize()
        assert "get_context" in result.instructions
        yield session


async def call(client, tool, **args):
    result = await client.call_tool(tool, args)
    assert not result.isError, result.content
    return result.structuredContent


class MCPTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        self.home = base / "index"
        self.a = base / "甲 项目"
        self.b = base / "乙"
        self.a.mkdir()
        self.b.mkdir()

    async def test_handoff(self):
        async with connect(self.home, self.a) as first:
            tools = (await first.list_tools()).tools
            self.assertEqual(
                {t.name for t in tools},
                {
                    "initialize_project",
                    "get_context",
                    "read_item",
                    "read_memory",
                    "report_progress",
                    "save_memory",
                    "join_item",
                    "post_message",
                    "read_messages",
                    "update_status",
                    "complete_item",
                },
            )
            self.assertFalse(any("path" in t.inputSchema["properties"] for t in tools))
            self.assertTrue((await first.call_tool("get_context", {})).isError)
            row = await call(first, "initialize_project")
            self.assertEqual(row, await call(first, "initialize_project"))
            self.assertFalse(list(self.a.iterdir()))
            result = await call(first, "report_progress", title="导入", progress="样本通过")
            self.assertEqual(result["id"], "I-1")
            await call(first, "save_memory", title="字符集", content="使用 UTF-8\n\n兼容 BOM")
        self.assertEqual(execute(self.home, {"op": "projects"})[0]["id"], row["id"])
        async with connect(self.home, roots=[self.a]) as second:
            summary = await call(second, "get_context")
            self.assertEqual(summary["item"][0]["progress"], "样本通过")
            self.assertNotIn("BOM", str(summary))
            self.assertFalse((await call(second, "get_context", query="导入"))["memory"])
            self.assertIn("BOM", (await call(second, "read_memory", memory_id="M-2"))["content"])
            updated = await call(
                second, "save_memory", memory_id="M-2", version=1, title="字符集", content="兼容 UTF-8"
            )
            self.assertEqual(updated["version"], 2)
            await call(
                second, "report_progress", item_id="I-1", version=1, progress="验证完毕", status="done"
            )
            history = (await call(second, "read_item", item_id="I-1"))["history"]
            self.assertEqual([x["progress"] for x in history], ["样本通过", "验证完毕"])

    async def test_isolation(self):
        roots = [self.a, self.b]
        async with connect(self.home, roots=roots) as client:
            self.assertTrue((await client.call_tool("get_context", {})).isError)
            roots.pop()
            await call(client, "initialize_project")
            await call(client, "report_progress", title="仅甲可见", progress="已检查")
            roots[0] = self.b
            self.assertTrue((await client.call_tool("get_context", {})).isError)
        async with connect(self.home, self.b) as other:
            await call(other, "initialize_project")
            self.assertFalse((await call(other, "get_context"))["item"])
            self.assertTrue((await other.call_tool("read_item", {"item_id": "I-1"})).isError)
        async with connect(self.home) as none:
            self.assertTrue((await none.call_tool("get_context", {})).isError)
            self.assertTrue((await call(none, "get_context", project_path=str(self.a)))["item"])

    async def test_concurrent(self):
        async with connect(self.home, self.a) as a, connect(self.home, self.a) as b:
            await call(a, "initialize_project")
            await call(a, "report_progress", title="测试", progress="已开始")
            results = await asyncio.gather(
                *(
                    client.call_tool(
                        "report_progress", {"item_id": "I-1", "version": 1, "progress": message}
                    )
                    for client, message in [(a, "甲"), (b, "乙")]
                )
            )
            self.assertEqual(sum(r.isError for r in results), 1)
            self.assertIn("版本冲突", str(next(r for r in results if r.isError).content))
            self.assertEqual((await call(b, "read_item", item_id="I-1"))["version"], 2)

    async def test_desktop_unbind_and_restore(self):
        async with connect(self.home, self.a) as agent:
            row = await call(agent, "initialize_project")
            await call(agent, "save_memory", title="编码", content="保留原始值")
            execute(self.home, {"op": "remove_project", "pid": row["id"], "version": 1})
            self.assertTrue((await agent.call_tool("get_context", {})).isError)
            self.assertTrue(
                (await agent.call_tool("report_progress", {"title": "测试", "progress": "暂停"})).isError
            )
            self.assertEqual(await call(agent, "initialize_project"), row)
            self.assertEqual(
                (await call(agent, "read_memory", memory_id="M-1"))["content"], "保留原始值"
            )

    async def test_collaboration(self):
        async with connect(self.home, self.a) as a, connect(self.home, self.a) as b:
            await call(a, "initialize_project")
            item = await call(a, "report_progress", title="去重", progress="准备样本")
            rid = item["id"]
            await call(a, "join_item", item_id=rid, agent="接口", role="接口去重")
            joined = await call(b, "join_item", item_id=rid, agent="测试")
            again = await call(b, "join_item", item_id=rid, agent="测试")
            self.assertEqual(joined, again)
            await asyncio.gather(
                call(a, "post_message", item_id=rid, agent="接口", message="@测试 请验证"),
                call(b, "post_message", item_id=rid, agent="测试", message="准备样本"),
            )
            messages = await call(a, "read_messages", item_id=rid, after=joined["version"])
            self.assertCountEqual(
                [e["text"] for e in messages["messages"]], ["@测试 请验证", "准备样本"]
            )
            incoming = await call(b, "read_messages", item_id=rid, mentions_for="测试")
            self.assertEqual([e["author"] for e in incoming["messages"]], ["接口"])
            waited = await call(
                b, "update_status", item_id=rid, agent="测试", status="waiting", note="@接口 还有空格"
            )
            self.assertEqual(waited["status"], "working")
            self.assertEqual(waited["members"][1]["state"], "waiting")
            self.assertTrue(
                (
                    await a.call_tool(
                        "complete_item",
                        {
                            "item_id": rid,
                            "version": messages["version"],
                            "agent": "接口",
                            "summary": "过期",
                        },
                    )
                ).isError
            )
            await call(a, "post_message", item_id=rid, agent="接口", message="@测试 已修复")
            more = await call(
                b, "read_messages", item_id=rid, after=incoming["cursor"], mentions_for="测试"
            )
            self.assertEqual([e["text"] for e in more["messages"]], ["@测试 已修复"])
        async with connect(self.home, self.a) as client:
            info = await call(client, "read_item", item_id=rid)
            self.assertEqual(len(info["members"]), 2)
            result = await call(
                client, "post_message", item_id=rid, agent="测试", message="回归通过", status="done"
            )
            self.assertEqual(result["status"], "working")
            done = await call(
                client,
                "complete_item",
                item_id=rid,
                version=result["version"],
                agent="接口",
                summary="已验收",
            )
            self.assertEqual(done["status"], "done")
            self.assertTrue(
                (
                    await client.call_tool(
                        "post_message", {"item_id": rid, "agent": "测试", "message": "迟到"}
                    )
                ).isError
            )
