**`tools/ci.sh` 拆成一组一个文件，每项检查做的事都没变**
- Why: 一万两千行的单个文件是改检查最大的阻力：改一组要在整个文件里找，跑着的时候不能改它，几处改动挤在同一个文件里；Studio 拆分那一轮就在它上面绊了三次。
- `tools/ci.sh` 只留开头的说明、选项、隔离和分发，开头 source `tools/ci/lib.sh`（计时和 ✓ ✗ 跳过、找不到 Chrome 和 WebGL 时怎么办、`files`、`vh`，以及不止一组用到的辅助函数）和 `tools/ci/groups/` 下的每个文件：一组一个，以组名命名，带着只有这组用的辅助函数，里面只有函数定义和注释。70 个函数原样搬过去，68 个逐字节相同；`tools/ci.sh` 的用法、输出、退出码，`--shard`、`--changed`、`--committed`、`OVH_CI_SHARDS` 和 CI 的 workflow 都不变。改了的两个是查检查本身的：`plumbing_checks` 测 `ci_select` 的小仓库换成新布局；`doc_checks` 核对组表时原来读 `tools/ci.sh` 的正文找 `*_checks` 函数，拆开后会悄悄找不到，改成读这几个文件，一个都没找到或比表里的组少时失败。
- `tools/ci.sh --changed`（`tools/ci_select.py`）把这几个文件按 bash 读它们的顺序拼成一份脚本来看：改在一组的文件里只跑那一组，改在 `lib.sh` 的辅助函数里跑调用它的组，改在 `tools/ci.sh` 的开头或分发里整跑；还没 `git add` 的新组文件也算，删掉一个组文件整跑。`python3 tools/ci_select.py --check` 还查每组恰好定义在以它命名的那个文件里、`tools/ci/groups/` 下的文件都是某一组的、同一个函数没有定义两次、`lib.sh` 和组文件里没有函数以外的代码。
- 新加一组检查：在 `tools/ci/groups/` 下加一个 `<组>.sh`，再在 `tools/ci-shards.txt` 里加一行（`CONTRIBUTING.md` 的"推送前自查"）。
