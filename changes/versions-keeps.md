**新增 `versions keep`：记下人说要保留的部分，修改时守住它**
- Why: 人看片时常说「这一段很好，以后别动」「这次修改原声别动」。这些话以前只在对话里，换了助手或会话就没人记得，后面的修改也没有东西拦着、没有东西核对。
- What: `bin/vh versions keep add <项目> <vN> --track picture|sound [--seconds s-e] [--lasts film|round] --said "<原话>"` 把一段画面或整条声音按某一版的样子记进 `.ovh/keeps.json`，带上原话、管多久（整支片子，或只管这一轮修改）；`keep list`、`keep end` 查看和结束，结束的也留着。保留项没结束时，它那一版不会被自动修剪或 `bin/vh clean` 挪走；`bin/vh patch` 被要求重画落在画面保留项里的帧会直接拒绝，并说明怎么结束它；`bin/vh versions audit` 逐条报告新版是不是还守着每一条（守住、重新编码过但看不出、被改了以及改在哪、没法判断以及原因）。
