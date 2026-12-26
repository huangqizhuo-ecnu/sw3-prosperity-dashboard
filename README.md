# 申万三级行业周度景气监测看板

覆盖 **22 个申万一级 → 43 个申万二级 → 60 个申万三级行业**，共 **91 个周度高频景气指标**（143 条行业-指标映射）的纯静态交互式监测网页，零外部 CDN 依赖，中国大陆无代理直连访问。

- **线上访问地址**：https://huangqizhuo-ecnu.github.io/sw3-prosperity-dashboard/
- **统一数据源**：Wind 终端 / Wind Excel 插件（`WindFunc.xla`，无需 WindPy 权限，支持全部 91 项行情与 EDB 指标）

## 每周日一键更新流程

1. 确认本机 **Wind 金融终端** 已处于登录状态。
2. 双击根目录下的 **`周日一键更新.bat`**（或在命令行运行 `python update_weekly.py --push`）。
3. 程序自动完成：
   - 通过 Excel COM 加载 `WindFunc.xla` 分批增量拉取全部 91 项 Wind 行情与 EDB 指标（保留本地缓存 `data/raw/raw_series_wind.json`，避免重复消耗额度）；
   - 按指标业务口径（日转周末 / 日转周均 / 日转周合计 / 原生周度 / 当周日均）聚合为周度序列，计算周环比与年初至今；
   - 执行数据质量校验（若校验失败则自动保留上一版公开快照）；
   - 原子更新 `public/api/weekly.json` 并通过已配置的仓库专用 SSH Deploy Key 免密 `git commit & push`，自动触发 GitHub Actions 发布至 GitHub Pages（约 30 秒生效）。

## 如需扩展历史区间

如需将历史起点从 `2026-01-01` 向前扩展至 3–5 年：
1. 修改 `config/metrics_catalog.json` 中的 `history_start`（例如改为 `"2022-01-01"`）；
2. 运行 `python update_weekly.py --full --push` 即可全量回补并同步更新线上网页。

## 本地预览

```bash
python scripts/serve.py
# 浏览器打开 http://127.0.0.1:8765
```
