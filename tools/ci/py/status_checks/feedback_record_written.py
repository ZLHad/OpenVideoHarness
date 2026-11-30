import json, sys
from pathlib import Path

project = Path(sys.argv[1])
record = project / "out/review/feedback/1-20261128-120000.json"
record.parent.mkdir()
record.write_text(json.dumps({"round": "1", "lang": "zh", "submitted_at": "2026-11-28T12:00:00+08:00",
                              "decisions": {"look": "L2"}, "items": [{"target": "range:3-4.5",
                              "status": "change", "text": "这里太快", "t": 3, "t1": 4.5}]}))
with (project / "REVIEW.md").open("a", encoding="utf-8") as f:
    f.write(f'\n## 审阅台反馈 · 关卡 1 · 2026-11-28\n- 反馈原件：`{record.relative_to(project)}`\n- 原话：“这里太快”\n- 定了：　改了：\n')
