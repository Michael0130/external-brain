"""One collaborative thread per item, sequenced by the item's existing revision."""

import json
import re
from datetime import datetime

from . import storage as store

NICK = re.compile(r"[\w-]{1,24}")
MENTION = re.compile(r"(?<![a-zA-Z0-9_@])@([\w-]+)")
STATES = ("working", "waiting", "done")
ACTIONS = ("join", "message", "status", "complete")
MAX_MEMBERS = 24


def validate(members, event):
    """Validate both live events and portable backups before storing them."""
    if not isinstance(members, list) or not 1 <= len(members) <= MAX_MEMBERS:
        raise ValueError("每条事项最多支持 24 名成员")
    names = set()
    for member in members:
        if not isinstance(member, dict) or set(member) != {"name", "client", "role", "state", "updated"}:
            raise ValueError("成员信息不完整")
        name = member["name"]
        if not NICK.fullmatch(name) or name in names:
            raise ValueError("成员名应为 1 至 24 个字母、数字、汉字、下划线或连字符，且不能重复")
        if (
            member["state"] not in STATES
            or not isinstance(member["role"], str)
            or not isinstance(member["client"], str)
            or not 1 <= len(member["client"]) <= 80
            or len(member["role"]) > 80
        ):
            raise ValueError("请检查成员状态和分工")
        datetime.fromisoformat(member["updated"])
        names.add(name)
    if event is None:
        return
    if (
        not isinstance(event, dict)
        or set(event) != {"action", "author", "text", "mentions"}
        or event["action"] not in ACTIONS
        or event["author"] not in names
        or not isinstance(event["text"], str)
        or not 0 < len(event["text"]) <= 8000
        or not isinstance(event["mentions"], list)
        or any(name not in names for name in event["mentions"])
    ):
        raise ValueError("无效的协作记录")


def append(db, pid, item_id, action, name, client, *, role="", text="", state=None, version=None):
    """Called under BEGIN IMMEDIATE. Independent posts never race on a client-side version."""
    item = store.get(db, pid, item_id, "item")
    if item["archived"] or item["status"] in ("done", "cancelled"):
        raise ValueError("事项已结束，请先重新打开事项")
    if action == "complete" and item["version"] != version:
        raise store.Conflict(item)
    members = [dict(m) for m in item.get("members", [])]
    member = next((m for m in members if m["name"] == name), None)
    if member and member["client"] != client:
        raise ValueError("该成员名已由其他客户端使用，请更换名称")
    text = text.strip()
    fields = {}
    if action == "join":
        role = role.strip()
        if member:
            if role and member["role"] != role:
                raise ValueError("该成员名已有不同分工，请使用另一个名字")
            return item
        member = {"name": name, "client": client, "role": role, "state": "working"}
        members.append(member)
        text = role or "加入协作"
        if item["status"] == "todo":
            fields["status"] = "working"
    elif not member:
        raise ValueError("请先用 join_item 加入事项")
    elif action == "status":
        if state not in STATES:
            raise ValueError("无效的成员状态")
        text = text or {"working": "开始工作", "waiting": "等待交接", "done": "已完成分工"}[state]
    elif action == "complete":
        fields.update(status="done", progress=text)
        state = "done"
    if not text:
        raise ValueError("请填写消息或完成摘要")
    if state:
        member["state"] = state
    member["updated"] = store.now()
    mentions = list(dict.fromkeys(MENTION.findall(text))) if action != "join" else []
    unknown = set(mentions) - {m["name"] for m in members}
    if unknown:
        raise ValueError("未加入本事项的成员：" + "、".join(sorted(unknown)))
    event = {"author": name, "text": text, "mentions": mentions, "action": action}
    validate(members, event)
    return store.save(
        db, pid, "item", fields, item_id, item["version"], actor=client, board=(members, event)
    )


def messages(db, pid, item_id, after, mentions_for=None):
    item = store.get(db, pid, item_id, "item")
    members = item.get("members", [])
    if after < 0 or after > item["version"]:
        raise ValueError("游标无效，请从 0 开始读取")
    if mentions_for is not None and not any(m["name"] == mentions_for for m in members):
        raise ValueError("成员不在本事项中")
    result = []
    cursor = after
    sql = "SELECT version,data FROM history WHERE seq=? AND version>? ORDER BY version"
    for version, raw in db.execute(sql, (item_id[2:], after)):
        record = json.loads(raw)
        event = record.get("event")
        if not event:
            event = {
                "action": "progress",
                "author": record.get("owner", "") if record["actor"] == "MCP" else record["actor"],
                "text": record["progress"],
                "mentions": [],
            }
        if mentions_for is not None and mentions_for not in event["mentions"]:
            cursor = version
            continue
        if len(result) == 30:
            break
        result.append({**event, "cursor": version, "updated": record["updated"]})
        cursor = version
    return {
        "messages": result,
        "members": members,
        "cursor": cursor,
        "more": cursor < item["version"],
        "version": item["version"],
        "status": store.item_status(item["status"]),
    }
