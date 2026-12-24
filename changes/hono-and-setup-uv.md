**`hono` 升到 4.13.28，CI 的 `setup-uv` 升到 v10.4.2**
- Why: `hono` 4.13.28 修了几处安全问题；它是 HyperFrames 的依赖，不进成片；这里改的是 `styles/_swatch` 的锁文件。`setup-uv` v10.4.2 修正了镜像设置在版本清单上不生效的问题。
- 改了 `styles/_swatch/package-lock.json` 和 `.github/workflows/ci.yml`，没有新增依赖或权限（#305、#293）。
