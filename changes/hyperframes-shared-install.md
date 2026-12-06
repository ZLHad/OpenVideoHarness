**HyperFrames 按版本共用本机安装**
- Why: 同一版本的 HyperFrames 原先要在每个项目里安装一次，重复的 `node_modules` 占用了磁盘空间。
- `new` 和 `hf-init` 默认在项目里记录精确版本，并复用共享缓存。已有项目优先使用自己的安装，`--local-deps` 可继续把依赖装进项目。
- `hf run` 调用项目实际使用的 HyperFrames。`doctor <项目>` 和 `status <项目>` 显示安装来源、版本及缺失时的补装命令。
