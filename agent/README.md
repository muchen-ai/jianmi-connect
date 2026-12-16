# 企业 HTTPS 入口

在运行简秘的同一台主机安装 Caddy 2，准备客户自己控制的域名、受信证书链和对应私钥。企业应用启用安全 Cookie 并只监听回环地址。网关不管理数据库、代理密钥或模型。

从仓库根目录执行，替换下列合成主机名及证书路径。私钥由企业保管，证书须与 JM_HOST 匹配。此示例只监听 127.0.0.1，不发起自动证书申请。

```sh
export JM_CERT=/path/to/enterprise.crt JM_KEY=/path/to/enterprise.key
export JM_HOST=jianmi.example.test JM_BIND=127.0.0.1 JM_PORT=8443 JM_WEB_PORT=4880
caddy validate --config agent/Caddyfile
caddy run --config agent/Caddyfile
```

从可信终端访问 https://jianmi.example.test:8443。选择企业已有 VPN 时由网络管理员将 JM_BIND 改为受控内网接口地址，限定访问网段，配置企业 DNS，测试证书更新和员工撤权。请勿绑定所有接口或向公网转发此管理入口。未部署受信证书时不要关闭证书校验。

## 手机接入

确认企业 Web 发行包包含移动站点的 `/m/index.html`、`/m/assets/` 和 `/m/static/`。网关只做转发，不会安装移动站点。企业主机上先检查 `http://127.0.0.1:4880/m/index.html` 的脚本来源以 `/m/assets/` 开头，防止旧发行包回退到电脑首页。

- 手机浏览器打开 `https://jianmi.example.test:8443/m/`。内网和远程网关均将 `/m`、`/m/` [内部重写](https://caddyserver.com/docs/caddyfile/directives/rewrite)到 `/m/index.html`，保留查询参数。静态文件和 `/api/v1/` 均使用相同域名和端口。
- 已安装的 App 使用 `https://jianmi.example.test:8443`。先检查该地址下的 `/api/v1/health`，已就绪企业应返回 `status=ok` 且 `initialized=true`，再用员工账号登录。手机上的 `127.0.0.1` 指向手机自身。

## 内网回环演练

在独立终端执行测试。需要 Python 3.9+、OpenSSL 3 和 Caddy 2。测试启动临时合成服务与本机证书，使用不可预测的回环端口，环境中已有的 JM_* 选项不会生效。

```sh
python3 tests/loopback.py
```
