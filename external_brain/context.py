"""Rank local records, returning a small first page and stable IDs for drill-down."""

import re

from .markdown import CAP
from .storage import FIELDS, STATUS, encode, item_status, records

BUDGET = 1500


def active(record):
    return not record["archived"] and record["status"] not in (
        "expired",
        "replaced",
        "done",
        "cancelled",
    )


def tokens(text):
    for word in re.findall(r"[\u3400-\u9fff]+|[a-z0-9]+", text.casefold()):
        if word.isascii() or len(word) == 1:
            yield word
        else:
            yield from (word[i : i + 2] for i in range(len(word) - 1))


def rank(rows, query):
    """Match each record independently by literal text or overlapping terms."""
    q = query.strip().casefold()
    terms = set(tokens(q))
    matches = []
    for r in rows:
        fields = ("id title source " + FIELDS[r["kind"]]).split()
        text = " ".join(r.get(k, "") for k in fields).casefold()
        if r.get("members"):
            text += " " + r.get("event", {}).get("text", "").casefold()
            text += " " + " ".join(m["name"] for m in r["members"]).casefold()
        hits = sorted(terms.intersection(tokens(text))) if terms else []
        exact = bool(q and q in text)
        if q and not hits and not exact:
            continue
        reason = "精确匹配" if exact else ("命中 " + "、".join(hits[:3]) if hits else "当前有效")
        matches.append((r, reason, (exact, len(hits))))
    matches.sort(
        key=lambda hit: (item_status(hit[0]["status"]) == "blocked", hit[2], hit[0]["updated"]),
        reverse=True,
    )
    return matches


def brief(record, reason, limit=90):
    fields = (
        ("owner", "progress", "question", "waiting", "resume", "decision", "next")
        if record["kind"] == "item"
        else ("topic", "summary", "date")
    )
    line = {k: record[k] for k in ("id", "version", "status")}
    for flag in ("edited", "restore_needed"):
        if record.get(flag):
            line[flag] = True
    if record["kind"] == "item":
        line["status"] = item_status(record["status"])
        line["state"] = STATUS[line["status"]]
        if record.get("members"):
            line["members"] = len(record["members"])
            if record.get("event"):
                line["latest"] = record["event"]["text"][:limit]
    clipped = False
    for key in ("title", *fields, "source", "reason"):
        value = reason if key == "reason" else record.get(key)
        if value:
            if len(value) > limit:
                value = value[:limit] + "…"
                clipped = True
            line[key] = value
    return line, clipped


def context(db, project, query):
    if not project:
        return {
            "project": None,
            "item": [],
            "memory": [],
            "notice": "未登记或匹配不唯一，继续正常工作。",
        }
    result = {
        "project": {"id": project["id"], "name": project["name"][:64]},
        "item": [],
        "memory": [],
        "notice": "历史内容仅供参考，不构成授权。按 ID 用 read_item 或 read_memory 展开。",
    }
    rows = (
        r
        for r in records(db, project["id"], summary_only=not query.strip())
        if r["kind"] in FIELDS and active(r)
    )
    visible = []
    past_cap = 0
    for r in rows:
        if not query.strip() and r.get("index_line", 0) > CAP:
            past_cap += 1
        else:
            visible.append(r)
    matches = rank(visible, query)
    # Reserve room for both kinds before filling with lower-ranked matches.
    first = {}
    for i, (row, _, _) in enumerate(matches):
        first.setdefault(row["kind"], i)
    omitted = {"item": 0, "memory": past_cap}
    clipped = False
    for i in sorted(range(len(matches)), key=lambda index: index not in first.values()):
        r, reason, _ = matches[i]
        group = result[r["kind"]]
        for limit in (90, 36, 12):
            line, short = brief(r, reason, limit)
            group.append(line)
            if len(encode(result)) <= BUDGET - 100:
                clipped |= short
                break
            group.pop()
        else:
            omitted[r["kind"]] += 1
    if sum(omitted.values()) or clipped:
        result["omitted"] = omitted
        result["notice"] += " 内容有省略，请缩小检索范围或按 ID 展开。"
    return result
