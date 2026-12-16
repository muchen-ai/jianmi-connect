# 企业自建 TCP 转发

仅当内网和已有 VPN 无法满足要求时选用。企业侧需要 [HTTPS 网关](../agent/README.md)和 frpc，中继侧单独运行 frps。每家企业隔离实例和端口，停止 frpc 即可关闭该企业的转发。仅转发业务 TLS，不转发 NAS、模型、数据库或企业内网管理入口。本文示例使用回环地址，未开放外部接口。

## 首先演练

从本仓根目录执行。已核对 Caddy 2.10.2、frp 0.72.1，另需 Python 3.9+ 和 OpenSSL 3。请先核验所用发行包的版本与签名。

```sh
python3 tests/loopback.py --relay
```

演练在临时目录创建证书与代理凭证，分别启动内网和远程入口、合成响应服务、frps 与 frpc。检查手机入口和资源路径、同源业务接口转发、企业设置与 AI 配置拦截。单独停止 frpc 后，检查员工中继口关闭、内网仍可访问。全部监听 127.0.0.1。此脚本只检查网关路由，真实员工登录、原件权限和公网连通性需独立验收。

## 复用企业公网主机

只有 IP 地址也可联调。将下文的主机名换为实际可达的 IP，业务和控制证书分别包含用于验证的 IP SAN。App 需要信任业务证书的签发机构。不得关闭证书验证。管理员可在企业内网「企业与备份」把 HTTPS 员工入口转换为连接码，员工手机只解码地址并在企业登录。生成连接码不代表代理已经连通。

按一家企业、一个中继实例配置。以下名称和端口仅作示例。已有企业 VPN 且手机能访问企业 HTTPS 服务时可省去中继。

| 入口 | 谁连接 | 部署位置与凭据 |
| --- | --- | --- |
| `office.example.test:19443` | 员工手机或电脑 | DNS 指向中继。中继只转发 TCP，业务证书及私钥留在企业主机 |
| `relay.example.test:17400` | 企业 frpc 主动出站 | DNS 可指向同一台中继。frps 持有独立控制证书，frpc 校验该域名和 [CA 证书](https://gofrp.org/en/docs/features/common/network/network-tls/) |
| `127.0.0.1:8444` | 本机 frpc | 远程专用 Caddy 终止业务 TLS，转发到本机 Web 的 `4880` 端口 |

1. 在企业主机确认已完成初始化、启用安全 Cookie，并装有[手机站点](../agent/README.md#手机接入)。中继不安装企业应用，不存放业务私钥、账号或模型。
2. 将下节示例中的 `JM_RELAY_BIND` 换成中继机器实际拥有的[受控网卡地址](https://gofrp.org/en/docs/reference/server-configures/)，例如云主机映射公网 IP 的私网地址。按实际网络限制控制口只接收企业代理的连接，业务口只授权给试点用户网络。保留公司侧所有服务端口在内网。中继前若有负载均衡，使用 TCP 透传，不在公网解密 HTTPS。
3. 企业端设置 `JM_HOST=office.example.test` 和 `JM_RELAY_HOST=relay.example.test`，替换为自有域名。按下节顺序启动 frps、远程 Caddy、frpc。frpc 与 frps 的 `JM_CONTROL_PORT`、`JM_RELAY_PORT` 和令牌分别一致。frpc 的 `JM_REMOTE_PORT` 指向企业远程 Caddy。
4. 手机切到获准的外部网络，浏览器访问 `https://office.example.test:19443/m/`，App 只填 `https://office.example.test:19443`。用合成员工账号检查登录、上传、下载与回执。再用合成老板账号确认远程请求 `/api/v1/settings/ai` 返回 403，内网入口仍可管理。停用员工后检查原有会话与下载失效。停止 frpc 后确认外部入口关闭、内网仍可收件。

## 两侧独立配置

客户为两台机器分别配置受限账号。中继控制通道使用单独证书和受信 CA。代理令牌文件由客户随机生成并通过安全渠道放在两侧，仅服务账号可读。业务私钥只保留在企业机器。下列路径均为占位，证书须匹配主机名。

中继主机只运行 [frps.toml](frps.toml)，绑定地址默认本机。代理只允许分配一个约定端口。

```sh
export JM_RELAY_BIND=127.0.0.1 JM_CONTROL_PORT=17400 JM_RELAY_PORT=19443
export JM_TOKEN_FILE=/path/to/tunnel.token
export JM_RELAY_CERT=/path/to/control.crt JM_RELAY_KEY=/path/to/control.key
frps verify -c relay/frps.toml
frps -c relay/frps.toml
```

企业主机单独运行[远程专用网关](../agent/Caddyfile.remote)。此网关固定监听本机，向业务 Web 反向代理，仅供 frpc 使用。与内网入口使用不同端口，证书覆盖员工访问时使用的企业域名。两个命令分开运行。

```sh
export JM_HOST=jianmi.example.test JM_REMOTE_PORT=8444 JM_WEB_PORT=4880
export JM_CERT=/path/to/enterprise.crt JM_KEY=/path/to/enterprise.key
caddy validate --config agent/Caddyfile.remote --adapter caddyfile
caddy run --config agent/Caddyfile.remote --adapter caddyfile
```

企业主机还需[代理配置](../agent/frpc.toml)。仅向客户确认的中继地址建立出站控制连接。JM_RELAY_CA 须能验证控制通道证书及 JM_RELAY_HOST。代理进程无需读取业务私钥。

```sh
export JM_RELAY_HOST=127.0.0.1 JM_CONTROL_PORT=17400 JM_RELAY_PORT=19443
export JM_TOKEN_FILE=/path/to/tunnel.token JM_RELAY_CA=/path/to/control-ca.crt
export JM_REMOTE_PORT=8444
frpc verify -c agent/frpc.toml
frpc -c agent/frpc.toml
```

## 同一公网 IP 下的会话隔离

不同端口仍可能收到同一主机的浏览器 Cookie。内网与远程企业网关向应用转发时只保留 `JIANMI_SESSION`。独立运营台使用不同的 IP 或域名。共用 IP 试点时，给运营台单独的浏览器配置文件，禁止用它访问员工端或同 IP 的其他站点。企业员工端口示例为 `19443`，运营台端口示例为 `18443`，两端不共用证书私钥。

## 投用前

- 企业管理员另行决定受控监听接口、访问来源、域名、证书轮换与维护窗口。中继会见到来源、时间、流量大小等元数据。记录保留和访问权限须经客户确认。
- 远程入口默认拒绝管理、设置、初始化、授权、设备、审计与工具凭据路径，成员接口仅放行 GET。登录、账号资料与本人会话管理保持可用。升级接口时同步更新路由验收。
- 远程网关覆盖请求头 `X-Jianmi-Remote: 1`，内网网关移除该头。企业服务据此识别远程入口，并按身份、项目和原件权限逐次鉴权。
- 上线前逐项执行[验收清单](../docs/acceptance.md)。停用转发时关闭企业代理并确认外部连接中断。人员撤权时另由业务系统撤销员工会话及设备。严格离线客户不运行上述服务。
