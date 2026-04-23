"""
Восстановление файлов BOSS из jsonl-лога Claude-сессии.

Стратегия:
  - идём по jsonl сверху вниз
  - Read tool result  -> перезаписываем в памяти актуальным снимком
  - Write             -> ставим содержимое целиком
  - Edit (успешный)   -> применяем old_string -> new_string к содержимому в памяти
В конце — записываем всё на диск.
"""

import json
import os
import sys
from pathlib import Path

LOG = Path(r"C:\Users\Dell\.claude\projects\c--Users-Dell-VIBE-CODING-BOSS\82b5ed2a-8033-4644-8b9c-3e56943b518c.jsonl")
DRY_RUN = "--write" not in sys.argv

TARGETS = {
    r"c:\users\dell\vibe coding\.gitignore",
    r"c:\users\dell\vibe coding\boss\01_goals.md",
    r"c:\users\dell\vibe coding\boss\02_daily_tasks.md",
    r"c:\users\dell\vibe coding\boss\03_calendar.md",
    r"c:\users\dell\vibe coding\boss\04_ideas.md",
    r"c:\users\dell\vibe coding\boss\05_clients.md",
    r"c:\users\dell\vibe coding\boss\bot\ai_brain.py",
    r"c:\users\dell\vibe coding\boss\bot\boss_data.json",
    r"c:\users\dell\vibe coding\boss\bot\bot.py",
    r"c:\users\dell\vibe coding\boss\bot\requirements.txt",
    r"c:\users\dell\vibe coding\boss\bot\scheduler.py",
    r"c:\users\dell\vibe coding\boss\bot\storage.py",
}

def norm(p):
    return p.replace("/", "\\").lower().strip()

files = {}                      # path -> content (last known)
pending_edits = {}              # tool_use_id -> (path, old, new, replace_all)
pending_writes = {}             # tool_use_id -> (path, content)
stats = {"read": 0, "write": 0, "edit_ok": 0, "edit_miss": 0}

with LOG.open("r", encoding="utf-8") as f:
    for line in f:
        try:
            ev = json.loads(line)
        except Exception:
            continue
        msg = ev.get("message") or {}
        content = msg.get("content")
        if not content:
            continue
        if ev.get("type") == "assistant" and isinstance(content, list):
            for c in content:
                if c.get("type") != "tool_use":
                    continue
                name = c.get("name")
                inp = c.get("input") or {}
                tid = c.get("id")
                if name == "Write":
                    p = norm(inp.get("file_path", ""))
                    if p in TARGETS:
                        pending_writes[tid] = (p, inp.get("content", ""))
                elif name == "Edit":
                    p = norm(inp.get("file_path", ""))
                    if p in TARGETS:
                        pending_edits[tid] = (
                            p,
                            inp.get("old_string", ""),
                            inp.get("new_string", ""),
                            bool(inp.get("replace_all")),
                        )
        elif ev.get("type") == "user" and isinstance(content, list):
            # tool_result — смотрим toolUseResult для Read (там полный file.content)
            tur = ev.get("toolUseResult") or {}
            if isinstance(tur, dict) and tur.get("type") == "text":
                fobj = tur.get("file") or {}
                fp = norm(fobj.get("filePath", ""))
                if fp in TARGETS and "content" in fobj:
                    files[fp] = fobj["content"]
                    stats["read"] += 1
            # подтверждения write/edit
            for c in content:
                if c.get("type") != "tool_result":
                    continue
                tid = c.get("tool_use_id")
                text = c.get("content", "")
                if isinstance(text, list):
                    text = " ".join(x.get("text", "") for x in text if isinstance(x, dict))
                ok = "successfully" in text or "updated successfully" in text or "has been" in text
                if tid in pending_writes and ok:
                    p, body = pending_writes.pop(tid)
                    files[p] = body
                    stats["write"] += 1
                elif tid in pending_edits and ok:
                    p, old, new, ra = pending_edits.pop(tid)
                    cur = files.get(p, "")
                    if old in cur:
                        files[p] = cur.replace(old, new) if ra else cur.replace(old, new, 1)
                        stats["edit_ok"] += 1
                    else:
                        # edit мог быть вне контекста — попробуем всё равно (может это был Write-подобный sentinel)
                        stats["edit_miss"] += 1

print(f"Stats: {stats}")
print(f"Reconstructed files: {len(files)}")
for p in sorted(files):
    print(f"  {p}  ({len(files[p])} chars)")

missing = TARGETS - set(files.keys())
if missing:
    print("\nNot reconstructed (no events found):")
    for m in sorted(missing):
        print(f"  {m}")

if not DRY_RUN:
    print("\nWriting to disk...")
    for p, body in files.items():
        out = Path(p)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(body, encoding="utf-8")
        print(f"  wrote {p}  ({len(body)} bytes)")
else:
    print("\n(dry-run — добавь --write чтобы записать на диск)")
