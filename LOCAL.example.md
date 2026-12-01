# LOCAL（本机环境，复制为 LOCAL.md 后填写；LOCAL.md 不提交）

- 硬件：{芯片 / GPU / 内存}
- 已装工具：{Node、ffmpeg、Python、uv、git、Chrome、LaTeX、Blender 的版本}（`bin/vh doctor --fill-local` 照本机写好这一行）
- 已装引擎：{ClaudeAnimationBase ✓ / HyperFrames / Blender / ManimGX}（`bin/vh doctor --fill-local` 照本机写好；canvas-film 内置，不用装）
- 渲染速度：{canvas-film、ClaudeAnimationBase 1080p 每帧耗时；其他引擎}（第一次渲染以后自己写）
- 可用的 API key（只写变量名，不写值）：{GEMINI_API_KEY / MINIMAX_API_KEY / ELEVENLABS_API_KEY / FAL_KEY / …}
- 个人资料目录：{论文、数据、素材放在哪里}
- 默认努力程度：{quick | standard | studio}（不填就是 standard；规则见 CLAUDE.md"努力程度"，对话里说的优先）
- 默认导演模式：{例如 hook=own, packaging=own；不填就按档位的默认}（规则见 playbook/01-pipeline.md 的"导演模式"，对话里说的优先）
- 审阅方式：{对话 | 审阅页}（默认审阅页；对话里说的优先）
- 子代理模型：{例如：默认便宜一档；3D 段落和整片评审用最强档}（不填就用便宜一档的；对话里说的优先）
- 默认预算：{例如每支片子 20 美元；写 不限 就是不设上限}（付费接口按它停；BRIEF 的 `Budget:` 优先，两处都没写就不调付费接口，见 CLAUDE.md 的底线）
- 素材许可：{strict | record}（不填就是 strict：NC、ND、BY-SA 和许可不明的素材 `bin/vh assets check` 判失败；record：都能用，记清并列出风险。BRIEF 的 `Assets:` 优先）
- 网页浏览器：{例如已装的 Google Chrome}（`bin/vh web` 默认复用 Chrome/Chromium，`CHROME_PATH` 可指定路径；Obscura 仅在显式 `--provider obscura` 时使用，按需另行安装）
- 声音库：{例如 ~/.ovh/sound}（`bin/vh sfx|bgm search`、`pick` 和 `sound add` 用；不填就是 ~/.ovh/sound；库在仓库外，文件是别人的作品）
- 偏好：{常用平台、画幅、配音音色、品牌色}
