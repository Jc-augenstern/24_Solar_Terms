# 节气讣告——家乡旧候纪念馆

以家乡节气的历史气候变化为主题的 Windows 本机交互作品。支持城市选择、24节气档案、年度曲线、本机点灯献花、1080×1440 PNG 导出和准备完成后的离线演示。“已故”是艺术评级，不代表天文学节气消失。

**34 城均已接入真实 ERA5 报告**，每城包含 24 个节气档案。独立“样例城”提供合成演示数据。可在 [34 城完整版](https://github.com/Jc-augenstern/24_Solar_Terms/releases/tag/era5-34-cities-v1) 下载单文件离线版和原始数据包。

## 新电脑启动（Windows PowerShell）

先安装 Git、Python **3.13**（包含 py 启动器）、Node.js **22.12+，建议24**，安装后重新打开终端。首次准备需要联网安装依赖，不下载天气。

```powershell
git clone --branch era5-34-cities-v1 https://github.com/Jc-augenstern/24_Solar_Terms.git
cd 24_Solar_Terms\demo
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\prepare.ps1
.\启动作品.cmd
```

也可以双击 `demo/首次准备.cmd`。启动器打开实际地址（默认 http://127.0.0.1:8765，占用时选8766—8775）。退出使用 `关闭作品.cmd`。数据库和运行目录按需自动创建，纪念记录仅属于本机。仓库不附带虚拟环境、node_modules 或 dist。

## 结构与技术

- `demo/frontend/src/`：React / TypeScript 页面、API、报告校验、ECharts 曲线、Canvas 海报。
- `demo/backend/app.py`：FastAPI API 与静态页面、SQLite 幂等纪念。
- `demo/scripts/`：ERA5 获取、节气日历、计算、校验、断点续跑。
- `demo/config/cities.json`：34城唯一注册表。
- `demo/data/reports/` 包含 34 城真实报告及演示样例，`demo/data/methodology/` 包含计算方法。
- `demo/tests/`、`demo/qa/`：单元/API测试、浏览器验收与独立数据审计脚本。
- [开发交接文档](docs/开发交接文档.md)：部署、所有接口、方法、逐城现状、双人分工与 Git 流程。
- [AGENTS.md](AGENTS.md)：后续 AI 开发约束；[数据来源与许可](docs/数据来源与交接.md)。

## 基础检查

在 `demo` 中运行：

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
cd frontend
npm.cmd run build
cd ..
Invoke-RestMethod http://127.0.0.1:8765/api/health
Invoke-RestMethod http://127.0.0.1:8765/api/v1/cities
```

完整浏览器验收使用 Chrome，在 `demo` 运行 `node qa/browser_multicity.mjs`，脚本会使用独立测试数据库。全量数据复核步骤见[数据来源与许可](docs/数据来源与交接.md#34-城公开数据包)。

## 数据与协作

34 城共 476 份 ERA5 分片。完整原始数据、日值 CSV、节气日历、星历及来源清单放在 Release 的 `era5-34-cities-raw.zip`。`manifest.json` 记录原始文件和报告的 SHA-256。首次交接时的覆盖范围保存在[历史快照](docs/交接数据快照.json)。

日常开发使用已有报告，复核使用已发布的原始数据包。新增下载由团队约定的唯一负责人执行。功能分支经 Pull Request 评审后合并到 `main`。

AI 辅助完成部分代码、测试和文档，团队仍需内容与设计终审。数据来自 Open-Meteo / Copernicus C3S / ECMWF ERA5，地理坐标来自 GeoNames；保留原数据署名。项目源码许可证由团队决定，本次不擅自指定开源许可证。

本次交付的独立克隆、构建、API和浏览器实测记录见[交付验证记录](docs/交付验证记录.md)。

后端增量已完成数据移交工具、任务与额度观测、并发事务修复和报告缓存，测试与性能记录见[后端开发验收](docs/后端开发验收.md)。
