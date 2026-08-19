# DeterminFlow Novel Plugins

这是从开源 [`DeterminFlow-Plugins`](https://github.com/alikon-art/DeterminFlow-Plugins)
独立维护的小说创作 Plugin 仓库，面向
[`ZLaoliu/DeterminFlow`](https://github.com/ZLaoliu/DeterminFlow)。仓库保留上游许可证，
后续小说工作流、Agent、Prompt 与 Script Library 的更新在此独立演进。
Plugin 可以扩展 Workflow、Agent、Prompt、Script Library（脚本库）和模型服务接入，
并由 Core 锁定到具体版本运行。

## 插件

| Plugin | 能力 |
|---|---|
| [`bishu-novel`](plugins/bishu-novel) | 无数据库、无 UUID 的本地小说生产流程 |
| [`public-api`](plugins/public-api) | 笔枢公益模型登录、模型目录、额度状态和 Provider（供应商）接入 |

## 安装

在 DeterminFlow 的 Plugin 页面填写：

- Git URL：`https://github.com/ZLaoliu/DeterminFlow-Novel-Plugins.git`
- Ref：精确 Commit 或 Release Tag
- Subdirectory：按需填写 `plugins/bishu-novel` 或 `plugins/public-api`

Core 会检查 Manifest 和资源，锁定精确 Commit，并在重启后启用 Plugin。

Plugin 当前与 Core 同机运行，拥有主进程可用的系统权限。请只安装可信来源，并为重要
工作区建立独立备份。

## License

本仓库使用 [GNU AGPL v3](LICENSE)（`AGPL-3.0-only`）许可证。
