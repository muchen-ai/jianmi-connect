# 简秘自建接入 · jianmi-connect

[快速入门](#快速入门) · [V1 接入与身份设计](docs/v1.md) · [五仓架构](#五仓架构) · [本仓目录](#本仓目录)

供企业管理员选择简秘的访问方式，规划内网、已有 VPN 或企业自建中继，并在试点前核对断网、撤权与恢复行为。

**提供 [企业 HTTPS 网关配置](agent/README.md)、[可选 TCP 自建转发](relay/README.md)与[本机回环演练](tests/loopback.py)。** 需另备 Caddy 和企业证书。转发还需 frp。仓库不含企业业务软件或商业托管服务，仅下载本仓库不会开通远程访问。

## 五仓架构

![简秘私有化部署架构与五个仓库的职责](docs/architecture.svg)

[打开架构图](docs/architecture.svg) · 五个仓库可放在同一工作目录下，按需单独获取。下表第一列是仓库文件夹，最后一列的路径相对于各自仓库根目录。

| 仓库文件夹 | 可见性 | 职责 | 从哪里开始 |
| --- | --- | --- | --- |
| `jianmi-core/` | 私有 | 企业端与统一工作台 | 手机和电脑打开企业工作台，按岗位展示资料与操作 |
| `jianmi-platform/` | 私有 | 运营、交付与授权 | 服务商管理客户开通和授权签发 |
| [`jianmi-deploy/`](https://github.com/muchen-ai/jianmi-deploy) | 公开 | 私有化部署 | `scripts/install.sh` 安装签名发行包，`docs/recovery.md` 说明备份、恢复与升级 |
| **[`jianmi-connect/`](#本仓目录)** | 公开 | 企业自建连接 | `agent/` 配置企业 HTTPS 网关，`relay/` 提供可选自建中继，`tests/` 验证断连行为 |
| [`jianmi-integrations/`](https://github.com/muchen-ai/jianmi-integrations) | 公开 | 开放工具集成 | `mcp/jianmi-mcp-server/` 提供本人待办数量工具，`skills/` 提供离线示例 |

## 快速入门

1. 先读[接入路线](docs/self-hosting.md)。仅在办公室使用或已有企业 VPN 时，复用[企业 HTTPS 网关](agent/README.md)即可。手机浏览器打开企业地址下的 `/m/`，App 填企业 HTTPS 地址，不附加路径。
2. 需要异地办公且没有现成入口时，可[复用企业公网主机](relay/README.md#复用企业公网主机)。先落实入口维护、证书更新和紧急停用责任人。
3. 在获准的隔离测试环境中，使用合成资料逐项执行[断网与权限验收](docs/acceptance.md)。记录不适用项和未通过项，再决定是否开放远程访问。

## 本仓目录

### 自建连接工程

从企业网关开始，先在回环环境验证接入，再按客户网络条件选择访问方式。

- [`agent/`](agent/)　企业端连接组件
- [`relay/`](relay/)　自建中继服务
- [`client-sdk/`](client-sdk/)　客户端连接 SDK
- [`adapters/`](adapters/)　第三方网络组件适配
- [`docker/`](docker/)　连接组件容器部署
- [`examples/`](examples/)　连接示例
- [`docs/`](docs/)　自建路线与验收文档

### 接入指南与验收资料

| 路径 | 内容 |
| --- | --- |
| `README.md` | 适用场景、当前交付范围和阅读顺序 |
| [`docs/`](docs/) | [架构图](docs/architecture.svg)、自建接入路线和验收清单 |
| [`docs/self-hosting.md`](docs/self-hosting.md) | 选择接入方式、核对管理边界、准备回退 |
| [`docs/acceptance.md`](docs/acceptance.md) | 断网、重连、撤权和跨企业隔离测试 |
| `.gitignore` | 排除常见的本机配置、证书和网络记录 |
| [`LICENSE`](LICENSE) | Apache License 2.0 标准文本 |

## 许可

本仓库内容采用 [Apache License 2.0](LICENSE)。独立发行的软件和第三方组件遵循各自的许可。
