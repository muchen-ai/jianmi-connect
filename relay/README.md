# 企业自建 TCP 转发

仅当内网和已有 VPN 无法满足要求时选用。企业侧需要 [HTTPS 网关](../agent/README.md)和 frpc，中继侧单独运行 frps。每家企业隔离实例和端口，停止 frpc 即可关闭该企业的转发。仅转发业务 TLS，不转发 NAS、模型、数据库或企业内网管理入口。本文示例使用回环地址，未开放外部接口。

## 首先演练

从本仓根目录执行。已核对 Caddy 2.10.2、frp 0.72.1，另需 Python 3.9+ 和 OpenSSL 3。请先核验所用发行包的版本与签名。

```sh
python3 tests/loopback.py --relay
```

演练在临时目录动态创建证书与代理凭证，分别启动内网和远程入口、合成业务服务、frps 与 frpc。检验业务 HTTPS 证书、员工激活、管理路径限制，以及停用转发后内网仍可访问。所有监听均在 127.0.0.1。未验证实际公网连通性和业务系统权限。

## 两侧独立配置

客户为两台机器分别配置受限账号。中继控制通道使用单独证书和受信 CA。代理令牌文件由客户随机生成并通过安全渠道放在两侧，仅服务账号可读。业务私钥只保留在企业机器。下列路径均为占位，证书须匹配主机名。

中继主机只运行 [frps.toml](frps.toml)，绑定地址默认本机。代理只允许分配一个约定端口。

```sh
export JM_RELAY_BIND=127.0.0.1 JM_CONTROL_PORT=17400 JM_RELAY_PORT=18443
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
export JM_RELAY_HOST=127.0.0.1 JM_CONTROL_PORT=17400 JM_RELAY_PORT=18443
export JM_TOKEN_FILE=/path/to/tunnel.token JM_RELAY_CA=/path/to/control-ca.crt
export JM_REMOTE_PORT=8444
frpc verify -c agent/frpc.toml
frpc -c agent/frpc.toml
```

## 投用前

- 企业管理员另行决定受控监听接口、访问来源、域名、证书轮换与维护窗口。中继会见到来源、时间、流量大小等元数据。记录保留和访问权限须经客户确认。
- 远程入口默认拒绝管理、设置、初始化、授权、设备、审计与工具凭据路径，成员接口仅放行 GET。登录、账号资料与本人会话管理保持可用。升级接口时同步更新路由验收。
- 远程网关覆盖请求头 `X-Jianmi-Remote: 1`，内网网关移除该头。应用可据此隐藏管理入口。此标记仅供界面展示，企业服务仍须按身份、项目和原件权限逐次鉴权。
- 上线前逐项执行[验收清单](../docs/acceptance.md)。停用转发时关闭企业代理并确认外部连接中断。人员撤权时另由业务系统撤销员工会话及设备。严格离线客户不运行上述服务。
