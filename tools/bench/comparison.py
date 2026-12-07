"""Compare like tasks, document read paths, and optional blind scores."""
from bench import measurement
from bench.bench_io import as_dict, as_list, delta, deltas, number

READPATH_COLUMNS = ("quick", "start", "standard", "sound", "max", "engine")
TASK_COLUMNS = ("floor_pass_rate", "still_share", "opening_events", "slide_deck_risk", *measurement.USAGE)


def docs_delta(docs_a, docs_b):
    docs = {key: delta(docs_a.get(key), docs_b.get(key)) for key in ("claude_bytes", "agents_bytes")}
    paths = []
    for source in (docs_a, docs_b):
        rows = (as_dict(row) for row in as_list(source.get("readpath")))
        paths.append({row["type"]: row for row in rows if isinstance(row.get("type"), str)})
    a, b = paths
    docs["readpath"] = {video_type: {key: delta(a[video_type].get(key), b[video_type].get(key)) for key in READPATH_COLUMNS}
                        for video_type in a if video_type in b}
    return docs


def av_scores(row):
    return as_dict(as_dict(row.get("av_review")).get("scores"))


def objective(rows_a, rows_b, docs_a, docs_b):
    common = [task_id for task_id in rows_a if task_id in rows_b]
    per_task = []
    for task_id in common:
        a, b = rows_a[task_id], rows_b[task_id]
        per_task.append({"id": task_id, "status": {"a": a["status"], "b": b["status"]},
                         "metrics": deltas(measurement.task_metrics(a), measurement.task_metrics(b)),
                         "av_review": deltas(av_scores(a), av_scores(b))})
    agg_a, agg_b = (measurement.aggregate([rows[task_id] for task_id in common]) for rows in (rows_a, rows_b))
    agg = {key: delta(agg_a[key], agg_b[key]) for key in agg_a if key != "mean_av_review_scores"}
    agg["mean_av_review_scores"] = deltas(agg_a["mean_av_review_scores"], agg_b["mean_av_review_scores"])
    return {"tasks": per_task, "aggregates": agg, "docs": docs_delta(docs_a, docs_b)}


def cell(value):
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:.4f}".rstrip("0").rstrip(".")
    return " ".join(str(value).splitlines()).replace("|", "\\|")


def table(headers, rows):
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    lines += ["| " + " | ".join(cell(value) for value in row) + " |" for row in rows]
    return "\n".join(lines)


def metric_table(metrics):
    return table(("指标", "A", "B", "B − A"),
                 ((key, values["a"], values["b"], values["delta"]) for key, values in metrics.items()))


def markdown(result):
    a, b = result["arm_a"], result["arm_b"]
    sections = ["# 基准运行对比", f"- A · {cell(a['label'])}\n- B · {cell(b['label'])}",
                "## 客观指标", "汇总使用双方都测量过的任务。底线通过率以有检查记录的任务为分母。空值以 — 表示。"]
    aggregates = result["aggregates"]
    av = aggregates["mean_av_review_scores"]
    sections.append(metric_table({key: value for key, value in aggregates.items() if key != "mean_av_review_scores"}))
    if av:
        sections += ["### AV review 平均分", metric_table(av)]
    sections.append("## 逐任务差值（B − A）")
    if result["tasks"]:
        sections.append(table(("任务", "A 状态", "B 状态", *TASK_COLUMNS),
                              ((row["id"], row["status"]["a"], row["status"]["b"],
                                *(row["metrics"][key]["delta"] for key in TASK_COLUMNS)) for row in result["tasks"])))
        av_rows = [(row["id"], dim, values["a"], values["b"], values["delta"])
                   for row in result["tasks"] for dim, values in row["av_review"].items()]
        if av_rows:
            sections += ["### 逐任务 AV review 分数", table(("任务", "维度", "A", "B", "B − A"), av_rows)]
    else:
        sections.append("两组的测量没有共同任务。")
    docs = result["docs"]
    sections += ["## 文档阅读量", metric_table({key: docs[key] for key in ("claude_bytes", "agents_bytes")})]
    if docs["readpath"]:
        sections += ["### 共同视频类型的阅读字符数差值（B − A）",
                     table(("类型", *READPATH_COLUMNS),
                           ((kind, *(values[key]["delta"] for key in READPATH_COLUMNS)) for kind, values in docs["readpath"].items()))]
    blind = result["blind"]
    if blind is not None:
        sections += ["## 盲评分数", metric_table(blind["scores"]), "### 两两比较票数",
                     table(("指标", "A", "B", "tie"),
                           ((key, wins["A"], wins["B"], wins["tie"]) for key, wins in blind["wins"].items())),
                     f"核心点子平均相似度 · {cell(number(blind['mean_idea_similarity']))}"]
    return "\n\n".join(sections) + "\n"
