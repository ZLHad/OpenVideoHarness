**`bin/vh readcheck`、`textcheck`、`determinism` 有了 `--json`**
- Why: 底线检查里这三条只有给人读的输出，程序要用得解析文字。
- 三条都加 `--json`：结论是一份记录打在标准输出上，给人读的行改到标准错误；形状照 `bin/vh check --json`：`version`、`tool`、`exit`、`verdict`、`counts`（`fail`、`warn`、`info`）、`findings`（每条 `kind`、`severity`、`message`、`t`、`t1`、`evidence`）。各自另有：readcheck 的每段字（时长、底线、目标）；textcheck 的读数统计，每个数仍在 `textcheck.json`；determinism 的每个时刻三种比法的 PSNR。schema 在 `tools/schemas/output/`，`contract_checks` 拿真命令对；失败一律是 `tools/jsonerr.py` 的形状（textcheck 什么都没量到也算失败，不算通过）。
- `readcheck --json` 只用于检查，和 `--budget`、`--export` 一起给是用法错误。`bin/vh textcheck`、`determinism` 找不到浏览器时，`--json` 也给出 `missing_tool`。
- 检查：`decision_checks`、`textcheck_checks`、`film_checks` 各加一条，解析三条命令的 JSON；`contract_checks` 把三条的输出和失败都对 schema。
