**几条命令说得更清楚：配乐、运镜、GIF、联系表、交付**
- Why: 从头到尾走了一遍，这几处会让人猜，或者直接抛出 ffmpeg 和 Python 的原文。
- `bin/vh bgm`、`bin/vh sfx` 的每个参数都有一句说明。`bin/vh bgm import` 导入 `bin/vh music` 作的曲子时，直接用旁边那份准确的节拍表，不再重新检测。
- `bin/vh motion plan`：落点超过片尾会提醒；`--snap-beat` 没有对上节拍时说明原因；开头的同一个冲突不再报两遍。
- `bin/vh gif` 写错参数时给用法。`bin/vh sheet <项目>` 取这个项目最新的成片，`bin/vh deliver <项目>` 会说该点名哪一支。`bin/vh music` 写不进目标文件夹时说一句话。
- 同一支片子同时跑两次 `bin/vh thumbs`，以前会互相删掉对方的图、两边都失败；现在排队，后一个直接用做好的。
