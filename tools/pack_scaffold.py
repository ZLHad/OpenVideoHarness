"""Starter content for pack init. All generated files use the existing pack formats."""
import json


def json_text(data):
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


PALETTE = {"bg": "#F4F3EE", "fg": "#202B32", "accent": "#276B73"}

STYLE_SWATCH = """export function renderAt(t, ctx, { palette }, { W, H, DUR }) {
  const progress = (1 - Math.cos(2 * Math.PI * t / DUR)) / 2;
  ctx.fillStyle = palette.bg;
  ctx.fillRect(0, 0, W, H);
  ctx.fillStyle = palette.fg;
  ctx.fillRect(W * 0.2, H * 0.48, W * 0.6, H * 0.04);
  ctx.fillStyle = palette.accent;
  ctx.fillRect(W * 0.2, H * 0.48, W * 0.6 * progress, H * 0.04);
}
"""

COMPONENT = """export const defaults = { duration: 2 };

export function state(params, t) {
  const duration = Math.max(0.001, params.duration ?? defaults.duration);
  return { progress: Math.max(0, Math.min(t / duration, 1)) };
}

export function canvas(ctx, { progress }, { x, y, width, height, color }) {
  ctx.fillStyle = color;
  ctx.fillRect(x, y, width * progress, height);
}
"""

COMPONENT_SWATCH = """import { defaults, state, canvas } from "../component.js";

export function renderAt(t, ctx, { palette }, { W, H }) {
  ctx.fillStyle = palette.bg;
  ctx.fillRect(0, 0, W, H);
  canvas(ctx, state(defaults, t), {
    x: W * 0.2, y: H * 0.48, width: W * 0.6, height: H * 0.04,
    color: palette.accent,
  });
}
"""

RECIPE = """---
id: "{slug}"
name: 逐步显现
one_liner: 用一根从固定起点增长的横条表示进度
family: data
role: [proof]
intent: [process]
energy: 2
duration_f: [60, 90]
types: [data]
engines: [canvas]
aspect: [landscape, portrait]
needs: [number]
sound: optional
pitfalls: [no-hold]
qa: {{peak: 30, settle: 60}}
status: draft
derived_from: []
---

# 逐步显现 · {slug}

## 意图

让观众看到进度怎样变化，以及这一步结束时到达了哪里。

## 阶段与时值

| 段 | 帧 | 动作 |
|---|---|---|
| 预备 | 0–8 | 给出刻度与起点 |
| 增长 | 8–30 | 横条从起点延伸到读数 |
| 落定 | 30–60 | 留够时间读完数值和单位 |

## 参数

横条长度由实际进度决定。读数较长时延长停留。

## 声音

可在横条落定时点一声短音。静音时由刻度和文字交代结果。

## 风格适配

按画幅调整横条宽度。沿用当前片子用于强调读数的颜色。

## 实现

每帧先算进度，再用 Canvas 的 fillRect 从固定起点画出相应长度。

## 已知坑

刻度中途变化会让两个进度难以比较。先定好全段的量程。

## 验收帧

- `peak`（第 30 帧）看横条末端是否对准读数。
- `settle`（第 60 帧）看数值与单位是否仍然完整可读。

## 来源

脚手架原创示例。
"""


def files_for(kind, slug, title):
    base = f"{kind}/{slug}"
    if kind == "taste":
        return {"taste/notes.md": "# 创作口味\n\n## 构图\n\n记录一个常用的取景方法和它适合的场景。\n"}
    if kind == "domains":
        return {"domains/guidelines.md": "# 领域指南\n\n## 事实与证据\n\n写下领域常用的证据，以及哪些说法需要核对出处。\n"}
    if kind == "types":
        return {
            f"{base}/type.json": json_text({"version": 1, "id": slug, "label": title, "default_engine": "page"}),
            f"{base}/TYPE.md": f"# {title}\n\n## 工作流\n\n先写观众需要看懂的步骤，再按步骤排镜头。\n",
        }
    if kind == "styles":
        tokens = {
            "slug": slug, "name": {"zh": title, "en": title}, "family": "map-data", "video_types": ["05"],
            "tags": {"pace": "medium", "aspect": "landscape", "cost": "seconds", "source": "own-film", "tone": "trust"},
            "swatch": {"spec": 1, "duration": 5}, "palette": PALETTE,
            "fonts": {"display": ["Arial"], "zh": ["PingFang SC", "Microsoft YaHei"]},
            "study": [{"work": "原创样片"}],
            "card": {"learned_from": "原创样片", "line": "用一根横条聚焦读数", "fit": "进度与读数",
                     "score": "无配乐", "instruments": "无", "sounds_like": "静音样片"},
        }
        return {
            f"{base}/tokens.json": json_text(tokens),
            f"{base}/STYLE.md": f"# {title} · {slug}\n\n一句话：浅底上用一根横条聚焦读数。\n\n"
                               "## 运动语法\n\n横条从固定起点伸展，强调色随时间覆盖轨道。\n",
            f"{base}/swatch.js": STYLE_SWATCH,
        }
    if kind == "recipes":
        return {f"{base}.md": RECIPE.format(slug=slug)}
    if kind == "components":
        slots = {"version": 1, "name": slug, "summary": "Draw a bar that fills over time.", "painters": ["canvas"],
                 "slots": [{"name": "duration", "type": "number", "default": 2, "text": "Seconds to fill the bar."}]}
        return {
            f"{base}/slots.json": json_text(slots),
            f"{base}/component.js": COMPONENT,
            f"{base}/sample/swatch.js": COMPONENT_SWATCH,
            f"{base}/sample/tokens.json": json_text({"palette": PALETTE}),
        }
    if kind == "sounds":
        return {"sounds/index.json": json_text({"version": 1, "sounds": []})}
    raise ValueError(f"no starter files for {kind!r}")
