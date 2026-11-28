# 应用目录

新电脑完整步骤、当前数据状态与协作规则见[仓库README](../README.md)及[开发交接文档](../docs/开发交接文档.md)。本目录是实际应用根目录，所有Python和cmd入口从这里运行。

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\prepare.ps1
.\启动作品.cmd
# 完成后
.\关闭作品.cmd
```

当前版本包含 34 城真实报告和独立演示样例。首次准备会安装依赖并构建前端。完整原始缓存和单文件离线版见[34 城完整版](https://github.com/Jc-augenstern/24_Solar_Terms/releases/tag/era5-34-cities-v1)。
