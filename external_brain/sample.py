"""Fictional data for the isolated demo. Never touches the installed project registry."""

from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import board, packages
from . import storage as store


def seed(root):
    root = root.resolve()
    folder = root / "data"
    for index, name in enumerate(("云栖商城", "拾光笔记")):
        path = root / ("cloud-shop" if index == 0 else "daybook")
        path.mkdir()
        p = packages.register(folder, {"root": str(path), "common": "", "remote": ""}, name)
        with closing(store.connect(Path(p["package"]))) as db, db:
            db.execute("BEGIN IMMEDIATE")
            pid = p["id"]

            def add(kind, minutes, pid=pid, *, previous=None, **fields):
                record = store.save(
                    db,
                    pid,
                    kind,
                    fields,
                    previous["id"] if previous else "",
                    previous["version"] if previous else None,
                )
                if kind == "item":
                    record["updated"] = (
                        datetime.now(timezone.utc) - timedelta(minutes=minutes)
                    ).isoformat(timespec="seconds")
                    db.execute(
                        "UPDATE records SET data=? WHERE seq=?", (store.encode(record), record["id"][2:])
                    )
                    db.execute(
                        "UPDATE history SET data=? WHERE seq=? AND version=?",
                        (store.encode(record), record["id"][2:], record["version"]),
                    )
                return record["id"]

            def item(
                title,
                status,
                owner,
                minutes,
                progress,
                next_step,
                acceptance,
                source="商品中心 · 需求评审",
                reports=(),
                pid=pid,
                **extra,
            ):
                previous = None
                for ago, text, step in reports:
                    rid = add(
                        "item",
                        ago,
                        previous=previous,
                        title=title,
                        status="working",
                        owner=owner,
                        progress=text,
                        next=step,
                        acceptance=acceptance,
                        source=source,
                    )
                    previous = store.get(db, pid, rid)
                return add(
                    "item",
                    minutes,
                    previous=previous,
                    title=title,
                    status=status,
                    owner=owner,
                    progress=progress,
                    next=next_step,
                    acceptance=acceptance,
                    source=source,
                    **extra,
                )

            def memory(title, topic, summary, body, source="项目评审"):
                return add(
                    "memory",
                    0,
                    title=title,
                    topic=topic,
                    summary=summary,
                    body=body,
                    source=source,
                )

            if index:
                item(
                    "确认笔记自动保存间隔",
                    "working",
                    "Claude Code",
                    8,
                    "已完成草稿保存和恢复。",
                    "补充断网恢复测试。",
                    "重启编辑器后能恢复最后一次保存的内容。",
                    "编辑器评审",
                )
                item(
                    "修复移动端的标题换行",
                    "working",
                    "Codex",
                    26,
                    "已在小屏设备上复现。",
                    "检查标题自动换行。",
                    "标题完整显示。",
                    "编辑器评审",
                )
                memory(
                    "未开启同步时只存本地",
                    "存储",
                    "新笔记默认写入本地资料库。",
                    "开启同步前，草稿和正文都留在当前设备。",
                )
                continue
            item(
                "修复收货地址回显问题",
                "done",
                "Codex",
                1720,
                "修复了修改地址后未刷新的问题。",
                "",
                "重新打开订单时显示最新地址。",
                "客服反馈",
                evidence="新增、编辑和删除地址的 6 个样本均已通过。",
            )
            item(
                "统一购物车空状态文案",
                "done",
                "Claude Code",
                320,
                "已更新购物车空状态提示。",
                "",
                "文案中提供继续购物的入口。",
                "体验走查",
                evidence="桌面和移动端均完成验收。",
            )
            item(
                "梳理商品分类字段映射",
                "todo",
                "Claude Code",
                1470,
                "供应商已提供商品模板。",
                "标注一级、二级分类的必填字段。",
                "提交一份与现有模板一致的字段表。",
            )
            item(
                "补充移动端下单测试",
                "todo",
                "Codex",
                186,
                "已整理核心购买路径。",
                "覆盖选规格、改数量和提交订单。",
                "三条路径均通过自动化测试。",
                "订单中心 · 测试计划",
            )
            item(
                "联调物流轨迹查询接口",
                "blocked",
                "Gemini CLI",
                92,
                "物流商测试环境维护，联调请求返回 503。恢复后继续验证。",
                "验证不同运输状态下的返回值。",
                "正确展示揽件、运输和签收事件。",
                "物流接入计划",
                waiting="物流服务商提供可用的沙箱运单号。",
                resume="收到测试单号后继续联调。",
            )
            item(
                "修复优惠券叠加计算偏差",
                "working",
                "Codex",
                68,
                "已定位到满减门槛的计算顺序。",
                "修正叠加逻辑并回归历史订单。",
                "实付金额与结算明细一致。",
                "客服反馈",
            )
            item(
                "补充退款流程单元测试",
                "working",
                "Claude Code",
                42,
                "已覆盖整单退款场景。",
                "增加部分退款和重复回调的测试用例。",
                "三种退款路径均通过测试。",
                "支付模块 · 技术评审",
            )
            item(
                "优化商品详情页加载速度",
                "working",
                "Claude Code",
                17,
                "把首屏主图换成 WebP 后，10 个样本的加载时间中位数降到了 2.3 秒。还有两页超过 2.5 秒。",
                "检查两张超大主图的尺寸，重新跑移动网络测试。",
                "移动网络下首屏加载时间小于 2.5 秒。",
                reports=[
                    (
                        58,
                        "采集了 10 个商品页的首屏数据，移动网络下加载时间中位数为 3.8 秒。",
                        "分析请求耗时。",
                    ),
                    (
                        36,
                        "首屏主图平均占传输量的 72%，已生成 WebP 对照样本。",
                        "对比压缩前后的加载时间。",
                    ),
                ],
            )
            item(
                "统一缺货商品的展示方式",
                "working",
                "Claude Code",
                12,
                "商品列表已能识别实时库存。",
                "根据展示策略更新列表和筛选逻辑。",
                "列表与详情页的库存状态一致。",
            )
            rid = item(
                "修复重复导入导致的订单翻倍",
                "working",
                "Codex",
                20,
                "用两份跨周订单表复现重复计入。",
                "",
                "同一份订单表导入两次，订单数和金额都应保持不变。",
                "订单中心 · 导入需求评审",
            )
            team = {
                "主控": ("Codex", "协调与验收"),
                "接口": ("Claude Code", "导入去重"),
                "前端": ("Codex", "展示导入结果"),
                "测试": ("Gemini CLI", "样本回归"),
            }
            for agent, (client, role) in team.items():
                board.append(db, pid, rid, "join", agent, client, role=role)
            for agent, text, state in (
                (
                    "主控",
                    "@接口 处理重复订单，@前端 展示跳过的数量。@测试 请用两份跨周订单表验证。",
                    "working",
                ),
                (
                    "接口",
                    "已按店铺和订单号去重。@前端 接口会返回 skipped_count，表示跳过的行数。",
                    "working",
                ),
                (
                    "前端",
                    "已显示跳过数量。第二次导入显示「新增 0 笔，跳过 12 笔」。@测试 可以联调了。",
                    "done",
                ),
                (
                    "测试",
                    "同一文件重复导入通过。跨周样本还有 3 笔重复，订单号末尾带空格。@接口 请在比对前清理空格。",
                    "waiting",
                ),
            ):
                board.append(db, pid, rid, "message", agent, team[agent][0], text=text, state=state)
            memory(
                "商品主图使用 1∶1 比例",
                "商品展示",
                "列表和详情页使用同一份正方形商品主图。",
                "上传时推荐 1200 × 1200 像素，列表页使用缩略图。",
            )
            memory(
                "金额统一按分存储",
                "支付与退款",
                "服务端用整数分保存金额，展示时转换为元。",
                "先计算整数合计，再格式化为显示金额，避免逐项舍入。",
            )
            memory(
                "退款回调按流水号去重",
                "支付与退款",
                "同一笔退款流水只能入账一次。",
                "收到重复回调时返回上一次处理结果。",
            )
            memory(
                "错误明细保留原始行号",
                "订单导入",
                "错误行号与上传文件中的行号保持一致。",
                "从 1 开始计数，包含表头和空行。",
            )
            memory(
                "单次最多导入 5,000 条订单",
                "订单导入",
                "超过上限时提示拆分文件。",
                "按有效数据行计数，表头和空行不计入。该限制来自仓库对账系统的单批处理能力。",
                "对账联调记录",
            )
            memory(
                "订单文件统一使用 UTF-8 编码",
                "订单导入",
                "订单导入仅接受 UTF-8 编码的 CSV 文件，兼容带 BOM 的文件。",
                "导入前检查文件编码，去掉文件开头的 BOM，再解析第一行列名。\n\n遇到无法正常解码的文件时，提示用户重新导出，避免收货人姓名出现乱码。",
                "订单中心 · 导入需求评审",
            )
    return folder
