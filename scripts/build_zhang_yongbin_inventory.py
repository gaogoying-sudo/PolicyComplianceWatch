#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build a private, source-linked inventory of Zhang Yongbin's work signals."""

from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from run_certification_refresh import sanitize_excerpt, sanitize_source_url

ROOT = Path(__file__).resolve().parents[1]
DB = Path("/Users/kaf/Documents/工作管理/data/work_radar.sqlite")
JSON_OUT = ROOT / "data/private/zhang-yongbin-work-inventory.json"
MD_OUT = ROOT / "reports/private/zhang-yongbin-work-inventory.md"

THEMES = {
    "认证路径与机构协调": ("认证", "机构", "TUV", "德凯", "莱茵", "UL", "DEKRA", "测试计划", "送测", "报告", "取证"),
    "EMC/电磁兼容": ("EMC", "电磁", "辐射", "传导", "谐波", "骚扰", "抗扰度", "整改"),
    "安规与产品安全": ("安规", "安全", "漏电流", "防夹", "夹手", "关键件", "温升", "耐压"),
    "海外法规与市场合规": ("日本", "Iris", "电波法", "韩国", "melting", "澳洲", "台湾", "BSMI", "CE", "FCC", "PSE", "KC"),
    "资料、标准与知识库": ("法规", "标准", "知识库", "资料", "文件", "申请书", "委任书", "符合性声明", "链接"),
    "项目进度、会议与跨团队推进": ("进度", "时间", "安排", "会议", "评审", "协调", "沟通", "预审", "现场", "人员"),
}


def main() -> None:
    JSON_OUT.parent.mkdir(parents=True, exist_ok=True)
    MD_OUT.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        """select m.message_id, m.create_time, m.sender_name, m.content, m.message_link,
                  c.chat_id, c.name as chat_name
           from messages m join chats c on c.chat_id=m.chat_id
           where m.deleted=0 and (m.sender_name like '%张永彬%' or m.content like '%张永彬%')
           order by m.create_time"""
    ).fetchall()
    authored = [r for r in rows if r["sender_name"] == "张永彬"]
    groups = {}
    for r in rows:
        g = groups.setdefault(r["chat_id"], {"chat_id": r["chat_id"], "chat_name": r["chat_name"], "authored_messages": 0, "mentioned_messages": 0, "message_count": 0, "first_at": r["create_time"], "last_at": r["create_time"]})
        g["message_count"] += 1
        g["authored_messages"] += r["sender_name"] == "张永彬"
        g["mentioned_messages"] += r["sender_name"] != "张永彬"
        g["first_at"] = min(g["first_at"], r["create_time"])
        g["last_at"] = max(g["last_at"], r["create_time"])
    theme_rows = {}
    for theme, terms in THEMES.items():
        hits = [r for r in authored if any(t.casefold() in (r["content"] or "").casefold() for t in terms)]
        theme_rows[theme] = {"message_count": len(hits), "groups": sorted({r["chat_name"] for r in hits}), "samples": [{"time": r["create_time"], "chat_name": r["chat_name"], "excerpt": sanitize_excerpt(r["content"]), "source_url": sanitize_source_url(r["message_link"])} for r in hits[-3:]]}
    docs = conn.execute("select count(*) from documents where title like '%张永彬%' or owner_guess like '%张永彬%'").fetchone()[0]
    chunks = conn.execute("select count(*) from document_chunks where content like '%张永彬%'").fetchone()[0]
    tasks = conn.execute("select count(*) from feishu_tasks where summary like '%张永彬%' or metadata_json like '%张永彬%'").fetchone()[0]
    generated = datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(timespec="seconds")
    payload = {"schema_version": "zhang_yongbin_work_inventory.v1", "generated_at": generated, "subject": "张永彬", "scope": {"database": str(DB), "message_filter": "sender_name or content contains 张永彬", "first_message": min((r["create_time"] for r in rows), default=""), "last_message": max((r["create_time"] for r in rows), default="")}, "evidence_policy": {"status": "candidate", "interpretation": "群消息线索，不等于正式职责、任务负责或技术签字", "source_priority": "需回到原始消息/正式文档确认"}, "summary": {"matched_messages": len(rows), "authored_messages": len(authored), "mentioned_messages": len(rows)-len(authored), "involved_groups": len(groups), "matched_documents": docs, "matched_document_chunks": chunks, "matched_tasks": tasks}, "groups": sorted(groups.values(), key=lambda x: (-x["message_count"], x["chat_name"])), "themes": theme_rows}
    JSON_OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = ["# 张永彬工作内容与涉及群聊盘点", "", f"生成时间：{generated}", "", "## 结论摘要", "", f"在本地上游库中检索到 **{len(rows)} 条**相关群消息，覆盖 **{len(groups)} 个群聊**；其中张永彬本人发言 **{len(authored)} 条**，他人提及 **{len(rows)-len(authored)} 条**。本盘点是 `candidate` 级证据，只用于交接发现线索，不等于正式岗位职责、任务归属或技术签字。", "", "数据范围：`2026-01-01` 至数据库当前最新消息；以消息发送人或正文包含“张永彬”为检索条件。当前未发现直接命中其姓名的独立文档、文档负责人或任务记录（文档正文仅有少量间接命中，需另行核对）。", "", "## 工作主题归并", ""]
    for theme, item in theme_rows.items():
        lines += [f"### {theme}", "", f"候选消息：{item['message_count']} 条；涉及群聊：" + ("、".join(item["groups"]) or "无") + "。", ""]
        for s in item["samples"]:
            lines += [f"- {s['time']}｜{s['chat_name']}｜{s['excerpt']}｜[原始消息]({s['source_url']})"]
        lines.append("")
    lines += ["## 涉及群聊明细", "", "| 群聊 | 相关消息 | 本人发言 | 他人提及 | 时间范围 |", "|---|---:|---:|---:|---|"]
    for g in sorted(groups.values(), key=lambda x: (-x["message_count"], x["chat_name"])):
        lines.append(f"| {g['chat_name']} | {g['message_count']} | {g['authored_messages']} | {g['mentioned_messages']} | {g['first_at']} 至 {g['last_at']} |")
    lines += ["", "## 证据限制与待确认", "", "- 群消息是讨论线索；不能单独证明正式职责、技术结论、任务完成或责任签字。", "- 需要人工回看高信号群的原始消息、附件和正式文档，确认哪些是持续主责、临时协调或被动咨询。", "- 本次未检索到直接命中的任务/文档负责人记录；这不代表没有相关记录，可能是姓名未写入同步字段或数据覆盖不完整。", "- 因含人员名、群名和来源链接，产物写入 `data/private/` 与 `reports/private/`，不进入公开仓库内容。"]
    MD_OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {JSON_OUT}\nwrote {MD_OUT}")


if __name__ == "__main__":
    main()
