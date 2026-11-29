# shellcheck shell=bash

readpath_report() {   # how much an agent reads before it starts, per effort level and type: printed as a baseline, no limit yet
  local out
  if out=$(python3 tools/readpath.py 2>&1); then printf '%s\n' "$out" | sed 's/^/  /'; ok "read path printed above (a baseline; no limit yet)"
  else echo "$out"; bad "tools/readpath.py"; fi
  # what a standard film reads before it starts is less than what it reads by the first draft, and the headings CLAUDE.md's
  # step 2 names are the ones it counts (playbook/01's 总表 and 规格, nothing of the stops): a renamed one stops the table,
  # it does not shrink it
  if out=$(python3 - <<'PY'
import json, subprocess, sys
sys.path.insert(0, "tools")
import readpath
rows = json.loads(subprocess.run([sys.executable, "tools/readpath.py", "--json"], capture_output=True, text=True).stdout)
bad = [r["type"] for r in rows if not 0 < r["start"] < r["standard"]]
step = next(line for line in open("CLAUDE.md", encoding="utf-8") if line.startswith("2. **读流程和自查**"))
bad += [w for w in ('总表', '规格', 'bin/vh effort', '每处交什么', '七层检查', '预算', '审阅页', '各引擎的取帧命令', '长片', '导演模式', 'next:', 'bin/vh know --show') if w not in step]
# what bin/vh new prints as the next step says the same as step 2: the effort print, 01's 总表 and 规格, no part of 02
for line in (x for x in open("bin/vh", encoding="utf-8") if '"   next     : the agent' in x):
    bad += [f"bin/vh new's next line lacks {w}" for w in ("bin/vh effort",) if w not in line]
    bad += [f"bin/vh new's next line names {w}, which step 2 leaves for later" for w in ("七层检查", "02-verification") if w in line]
    if "quick" not in line.split(")")[0]: bad += [f"bin/vh new's next line lacks {w}" for w in ("总表", "规格") if w not in line]
head = readpath.upto("playbook/01-pipeline.md", "## 努力程度")
bad += [f"playbook/01 before 努力程度 lacks {w}" for w in ("## 总表", "## 规格") if w not in head]
bad += [f"playbook/01 before 努力程度 has {w}, which is read at its stop" for w in ("## 人工关卡", "### ") if w in head]
print("; ".join(bad) or f"start is under standard for all {len(rows)} types, and CLAUDE.md's step 2 names the sections it counts; bin/vh new's next line says the same")
sys.exit(1 if bad else 0)
PY
  ); then ok "read path: $out"; else bad "read path: $out"; fi
  out=$(python3 -c 'import sys; sys.path.insert(0, "tools"); import readpath; print(len(readpath.upto("playbook/01-pipeline.md", "### 没有这一节")))' 2>&1); [ $? = 1 ] && case "$out" in *"has no heading starting with"*) ok "read path: a heading that is gone stops the table" ;; *) bad "read path, a heading that is gone: $out" ;; esac || bad "read path, a heading that is gone: $out"
}
