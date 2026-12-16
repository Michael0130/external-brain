"""Isolated browser panel and real MCP stdio clients. Requires Chrome and Playwright."""

import asyncio
import sys
import tempfile
import threading
from pathlib import Path

from playwright.async_api import async_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from test_mcp import call, connect

from external_brain.desktop import server


async def verify(browser, url, base, home):
    page = await browser.new_page(viewport={"width": 1240, "height": 765}, locale="zh-CN")
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(7000)
    await page.add_init_script("""window.pywebview={api:{
        transfer:async(pid,op)=>{window.transferred=[pid,op];return {message:"完成"}},
        check:async()=>({version:window.checked++ ? "0.10.0" : null}),
        install:async version=>{window.mockUpdate=version}
    }}; window.checked=0;
    Object.defineProperty(navigator,'clipboard',{value:{writeText:async t=>{window.copied=t}}});""")

    def button(label):
        return page.get_by_role("button", name=label, exact=True)

    await page.goto(url)
    await page.get_by_text("暂无项目").wait_for()
    assert not await page.locator(".guide").count()
    assert "v0.9" not in await page.locator("body").inner_text()
    await button("检查更新").wait_for()
    await page.locator('[data-a="guide"]').click()
    prompt = await page.locator(".promptText").inner_text()
    assert "initialize_project" in prompt and "get_context" in prompt and "stdio" in prompt
    assert "external-brain-mcp" in prompt and ".exe" not in prompt and "python" not in prompt
    await button("复制提示词").click()
    assert await page.evaluate("window.copied") == prompt
    await page.keyboard.press("Escape")
    await page.locator("#update").click()
    await button("立即更新").click()
    assert await page.evaluate("window.mockUpdate") == "0.10.0"

    async def change(noun):
        await button("新增" + noun).click()
        await page.locator("input[name=title]").fill("新增示例")
        await page.locator("textarea").fill("第一版")
        await button("保存" + noun).click()
        await page.locator("article h1").get_by_text("新增示例").wait_for()
        await button("编辑" + noun).click()
        await page.locator("input[name=title]").fill("改名示例")
        await page.locator("textarea").fill("第二版")
        await button("保存" + noun).click()
        await page.locator("article h1").get_by_text("改名示例").wait_for()
        await page.locator("article").get_by_text("第二版").wait_for()
        await button("删除" + noun).click()
        await button("取消").click()
        await button("删除" + noun).click()
        await button("确认删除" + noun).click()
        await page.locator("article h1").get_by_text("改名示例").wait_for(state="detached")

    a, b = base / "云栖商城", base / "拾光笔记"
    a.mkdir()
    b.mkdir()
    async with connect(home, a) as agent:
        await call(agent, "initialize_project")
        await page.locator("#project").get_by_text(a.name).wait_for()
        assert not await page.locator('[data-a="reveal"]').count()
        await call(agent, "report_progress", title="订单导入", progress="准备样本")
        await page.get_by_text("准备样本").wait_for()
        for v, message in enumerate(["验证订单号", "完成导入"], 1):
            await call(agent, "report_progress", item_id="I-1", version=v, progress=message)
        await page.get_by_text("完成导入").wait_for()
        assert await page.locator(".event").count() == 3
        await page.locator('[data-a="tab"]').nth(1).click()
        await call(agent, "save_memory", title="订单编码", content="使用 UTF-8\n\n兼容 BOM")
        await page.locator(".note").wait_for()
        await change("记忆")
        assert "兼容 BOM" in await page.locator(".note").inner_text()
        assert not await page.locator(
            '[data-a="reveal"],[data-a="register"],[data-a="link"],[data-a="forget"],[data-a="sync"]'
        ).count()
        await page.locator('[data-a="tab"]').first.click()
        await page.get_by_text("完成导入").wait_for()
        await change("事项")
        await button("编辑事项").click()
        await page.locator("textarea").fill("本地草稿")
        await call(agent, "report_progress", item_id="I-1", version=3, progress="并发写入")
        await button("保存事项").click()
        await page.locator('[role="alert"]').get_by_text("版本冲突", exact=False).wait_for()
        assert await page.locator("textarea").input_value() == "本地草稿"
        await button("取消").click()
        await page.locator("article").get_by_text("并发写入").wait_for()
        async with connect(home, a) as worker:
            await call(agent, "join_item", item_id="I-1", agent="接口", role="导入")
            await call(worker, "join_item", item_id="I-1", agent="测试", role="回归")
            await call(agent, "post_message", item_id="I-1", agent="接口", message="@测试 请复核")
            await call(
                worker, "post_message", item_id="I-1", agent="测试", message="等待样本", status="waiting"
            )
            await page.get_by_text("等待样本", exact=True).wait_for()
            assert await page.locator(".member").count() == 2
            assert "进行中" in await page.locator(".meta").inner_text()
            await page.get_by_text("@测试", exact=True).click()
            await page.locator("#activity .event").nth(1).wait_for()
            assert await page.locator("#activity .event").count() == 2
            await call(agent, "post_message", item_id="I-1", agent="接口", message="检查编码")
            await call(
                worker, "post_message", item_id="I-1", agent="测试", message="回归通过", status="done"
            )
            await page.get_by_text("回归通过", exact=True).wait_for()
            assert "检查编码" not in await page.locator("#activity").inner_text()
            await button("清除成员筛选").click()
            await page.get_by_text("检查编码", exact=True).wait_for()
        before = (await page.locator("#workspace").bounding_box())["width"]
        await page.locator("#split").press("ArrowLeft")
        assert (await page.locator("#workspace").bounding_box())["width"] > before
        await page.locator("#split").dblclick()
        assert await page.locator("#workspace #actions").count() == 1
        assert await page.locator("#actions").evaluate(
            "e=>e.lastElementChild.getBoundingClientRect().right<=innerWidth"
        )
        await page.locator('[data-a="guide"]').click()
        await page.locator("dialog .guide").wait_for()
        await page.keyboard.press("Escape")
    async with connect(home, b) as agent:
        second = await call(agent, "initialize_project")
        await call(agent, "report_progress", title="笔记导出", progress="正在导出")
    await page.wait_for_timeout(1750)
    await page.locator('[data-a="projects"]').click()
    await page.locator("#menu").get_by_text(b.name).click()
    await page.get_by_text("正在导出").wait_for()
    for label, op in [("导出项目数据", "export"), ("导入项目数据", "import")]:
        await button("切换项目").click()
        assert not (await button(label).inner_text()).strip()
        assert await button(label).get_attribute("title") == label
        await button(label).click()
        assert await page.evaluate("window.transferred") == [second["id"], op]
    assert "订单导入" not in await page.locator("body").inner_text()
    await page.set_viewport_size({"width": 410, "height": 780})
    await page.locator(".entry").first.click()
    await page.get_by_text("正在导出").wait_for()
    assert await page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    await page.locator("#back").click()
    await button("切换项目").click()
    await button("删除当前项目").click()
    await button("确认删除项目").click()
    await page.locator("#project").get_by_text(a.name).wait_for()
    async with connect(home, b) as agent:
        assert (await call(agent, "initialize_project"))["id"] == second["id"]
        assert (await call(agent, "read_item", item_id="I-1"))["progress"] == "正在导出"
    assert not list(a.iterdir()) and not list(b.iterdir())
    assert not errors, errors
    print(
        "LIVE PASS onboarding, mock update button, MCP initialization and live progress, memory, editing, deletion, conflicts, transfers, restore, narrow panel"
    )


async def main():
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        home = base / "data"
        with server(home) as app:
            threading.Thread(target=app.serve_forever, daemon=True).start()
            try:
                async with async_playwright() as pw:
                    browser = await pw.chromium.launch(channel="chrome", headless=True)
                    await verify(browser, "http://" + app.host + "/", base, home)
                    await browser.close()
            finally:
                app.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
