# TG 收藏管理工具合集（免安装版）

Windows 10/11 64 位。完整解压后双击 `start.bat` 打开图形窗口
（数字菜单版是 `menu.bat`）。

## 两大块
- **1-tdl-forward（收藏转移）**：tdl 扫码登录，独立的 `data` 文件夹。
- **2-screen-compare（快筛 + 对比）**：两个功能共用一份 `config.json`
  （api_id/api_hash/手机号/代理）和一份登录 `tg_session.session`，
  填一次、登录一次，两个都能用。报告文件互不冲突
  （screen-report.html / compare-report.html）。

tdl 的扫码登录与快筛/对比的登录互不通用，各登一次，之后免登录。

## 从旧包迁移
- 转移：旧 tdl 包的 `data` 复制到 `1-tdl-forward\`
- 快筛/对比：旧包的 `config.json` 复制到 `2-screen-compare\`；
  旧 session 文件改名为 `tg_session.session` 放同一文件夹；
  `baseline.json`（借用基准）也放这里。

成品免安装包见 Releases（tdl 转发精简版、元数据快筛、内容对比各自发行）。

整个文件夹含登录会话，不要发给别人。
