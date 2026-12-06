**项目保存内容包和 HyperFrames 的版本记录**
- Why: 把项目搬到另一台机器时，可以查清重渲所用的内容包和引擎是否与制作时一致。
- 新建项目、初始化 HyperFrames、附加风格或组件时按需写入 `.ovh/packs.lock`。安装层优先选用锁里记录的版本。
- `ovh pack verify` 报告缺失、版本变化、摘要变化或更高层覆盖，并给出恢复命令。`doctor` 和 `status` 提示锁异常。
