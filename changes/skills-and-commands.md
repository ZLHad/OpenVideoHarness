**Studio 移出公开仓库：这里只留制作底座，工程文件有了正式规范**
- Why: Studio 往后作为单独的 App 开发，公开仓库只放 Skills、`bin/vh`、引擎和规则；v0.10.0 是最后一个带 Studio 源码的公开版本，它的 Release 照旧可下载。
- `tools/desk/`（Studio 的窗口、控制台、agent 列、设置页、服务和它们的测试）移出；公开命令要用的读取和审阅页资源留在 `tools/project_reader.py`、`tools/review_feedback.py`、`tools/review_ui/`。`bin/vh desk` 和 `bin/vh gate --desk / --wait` 不再有；关卡出本地审阅页，人在对话里回复，agent 把原话记进 `REVIEW.md`。旧片子里 Studio 存下的反馈照样读得懂。
- `bin/vh studio [片子]` 还在，改成把片子交给装在仓库之外的 Studio：`$OVH_STUDIO`、OVH Studio 图标打开的目录、体验版目录，找到哪个用哪个，交过去时 `$OVH_PROJECTS` 指向这里的片子，`$OVH_CORE` 指向这个仓库。`bin/vh studio --install`（`install.sh --studio` 调它）把 v0.10.0 体验版装进单独的目录，把旧图标改绑过去（开着别的 Studio 目录的图标不动），并把体验版的 `projects/` 换成指向这里片子目录的链接：Studio 列出的、新建的都是这里的片子。`--where` 说找到了哪个；v0.10.0 小启动器图标的 `--icon open|alive|quit` 也照样交出去。
- 升级后的老用户：OVH Studio 图标还指向这个已经没有 Studio 的目录时，安装器和 `bin/vh doctor` 的 studio 一行都说怎么改绑。
- 新的 `docs/project-format.md`：工程文件规范（文件夹里有什么、人写的文档怎么读、客户端能写什么、要数据找哪条命令、版本和兼容）。新命令 `bin/vh version [--json]` 报 Core 的版本、格式版本和命令表版本，给客户端启动时对照。`tools/artifacts.json` 里 Studio 写的几类文件从 `legacy` 改标成 `app`。
- 私库里的 Studio 只放 App，经它找到的 Core 读写片子；它目前还 import 这里的 16 个模块，名单写在 `docs/project-format.md` 的过渡期一节，上面的名字改动当成接口变更，`tools/ci.sh` 每次核对名单上的名字都在。给 Studio 用的 `review.stage_for` 和 `settings.set_studio` 放回来了。
