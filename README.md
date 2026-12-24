# TG 收藏管理工具集（tg-saved-manager）

存放帮助管理 Telegram 收藏（Saved Messages）的自用工具：转移、筛查，
之后同类工具也放这里，每个工具一个文件夹，互不干扰。

## 工具一览

| 文件夹 | 用途 |
| --- | --- |
| [tdl-forward-portable](tdl-forward-portable/) | 收藏整批转移：账号 A 收藏 → A、B 共有的群组 → 账号 B 收藏。只直转（官方转发 API），受保护内容跳过并记清单，不下载、不重新上传。 |
| [tg-metadata-screen](tg-metadata-screen/) | 收藏视频元数据快筛：只用大小/时长/分辨率算码率，与同分辨率组中位对比，标出码率明显偏低（疑似后半段缺失）的视频，不下载视频。 |

每个文件夹内有各自的 README（使用方法）和《技术自述.md》（给外壳/二次开发对接用）。

## 说明

- 两个工具都是 Windows 10/11 64 位免安装便携版：完整解压后双击各自的 `start.bat`，
  不需要预装 Python 等环境。便携包 zip 不在本仓库内（见 Releases 或单独分发），
  本仓库只放源码与文档。
- 登录会话、配置、进度都保存在各自解压文件夹本地（如 `data/`、`config.json`、
  `*.session`），含账号凭据，不要外发，也不要提交到仓库（已由 `.gitignore` 排除）。
- api_id / api_hash / 验证码只填在自己电脑的工具窗口里，不要发给任何人。
- 自动化操作 Telegram 有低概率风控/限流风险，不能保证为零；建议先小批量试运行再跑全量。

## 许可证

各工具许可证见其文件夹内说明；`tdl-forward-portable` 基于开源项目
[tdl](https://github.com/iyear/tdl)（AGPL-3.0），许可证文件在该文件夹内。
