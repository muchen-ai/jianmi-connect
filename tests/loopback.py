"""仅本机回环，证书、服务、目录均为临时测试专用。"""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import argparse
import http.client
import secrets
import os
from pathlib import Path
import socket
import ssl
import subprocess
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]


def port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return str(sock.getsockname()[1])


class Echo(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header('Test-Remote', self.headers.get('X-Jianmi-Remote', 'absent'))
        self.send_header('Test-Path', self.path)
        self.end_headers()
        self.wfile.write(b'synthetic')

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get('Content-Length', 0)))
        if (self.headers.get_all('Cookie') != ['JIANMI_SESSION=demo_42==']
                or self.headers.get('X-CSRF-TOKEN') != 'synthetic'
                or self.headers.get('X-Jianmi-Viewer') != 'sample'
                or body != b'synthetic\x00body'):
            self.send_error(400)
            return
        self.do_GET()

    def log_message(self, *args):
        pass


@contextmanager
def service(cmd, env, listen):
    process = subprocess.Popen(cmd, env=env, cwd=ROOT)
    try:
        for _ in range(100):
            if process.poll() is not None:
                raise RuntimeError(f'{cmd[0]} 未成功启动')
            try:
                with socket.create_connection(('127.0.0.1', int(listen)), timeout=1):
                    break
            except OSError:
                time.sleep(.1)
        else:
            raise TimeoutError(cmd[0])
        yield
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=5)


def verify(ctx, listen, path, expected, method='GET', remote=False, upstream=None):
    conn = http.client.HTTPSConnection('127.0.0.1', int(listen), context=ctx, timeout=4)
    try:
        headers = {'X-Jianmi-Remote': 'client-supplied'}
        if method == 'POST':
            headers.update({'Cookie': 'JIANMI_OPS=test; JIANMI_SESSION=demo_42==; other=test',
                            'X-CSRF-TOKEN': 'synthetic',
                            'X-Jianmi-Viewer': 'sample'})
        conn.request(method, path, body=b'synthetic\x00body' if method == 'POST' else None,
                     headers=headers)
        response = conn.getresponse()
        if response.status != expected:
            raise ValueError(f'{path} 预期 {expected} 实际 {response.status}')
        if expected == 200 and response.read() != b'synthetic':
            raise ValueError('未收到测试响应')
        if expected == 200 and response.getheader('Test-Path') != (upstream or path):
            raise ValueError(f'{path} 转发路径不正确')
        if expected == 200 and response.getheader('Test-Remote') != ('1' if remote else 'absent'):
            raise ValueError('入口标记未正确设置')
    finally:
        conn.close()


def mobile(ctx, listen, remote):
    verify(ctx, listen, '/m', 200, remote=remote, upstream='/m/index.html')
    verify(ctx, listen, '/m/?v=2', 200, remote=remote, upstream='/m/index.html?v=2')
    for path in ['/m/index.html', '/m/assets/app.js', '/m/static/logo.png',
                 '/api/v1/projects', '/api/v1/tasks', '/api/v1/receipts?mine=true']:
        verify(ctx, listen, path, 200, remote=remote)
    for action in ['receipts', 'assistant']:
        verify(ctx, listen, '/api/v1/projects/sample/' + action, 200, 'POST', remote)


@contextmanager
def relay(env, tmp, ca, ca_key, openssl, extensions):
    token = tmp / 'test.token'
    token.write_text(secrets.token_hex(32))
    key, crt, csr = tmp / 'relay.key', tmp / 'relay.crt', tmp / 'relay.csr'
    openssl('req', '-newkey', 'rsa:2048', '-nodes', '-subj', '/CN=127.0.0.1',
            '-out', csr, '-keyout', key)
    openssl('x509', '-req', '-in', csr, '-CA', ca, '-CAkey', ca_key, '-days', '1',
            '-CAcreateserial', '-extfile', extensions, '-out', crt)
    control, remote, entry = port(), port(), port()
    base = dict(PATH=env['PATH'], HOME=str(tmp), JM_TOKEN_FILE=str(token),
                JM_CONTROL_PORT=control, JM_RELAY_PORT=entry)
    frps = dict(base, JM_RELAY_BIND='127.0.0.1', JM_RELAY_CERT=str(crt),
                JM_RELAY_KEY=str(key))
    frpc = dict(base, JM_RELAY_HOST='127.0.0.1', JM_RELAY_CA=str(ca),
                JM_REMOTE_PORT=remote)
    for binary, config, scope in [('frps', 'relay/frps.toml', frps),
                                  ('frpc', 'agent/frpc.toml', frpc)]:
        subprocess.run([binary, 'verify', '-c', config], cwd=ROOT, env=scope, check=True)
    with service(['caddy', 'run', '--config', 'agent/Caddyfile.remote'],
                 dict(env, JM_REMOTE_PORT=remote), remote), service(
                     ['frps', '-c', 'relay/frps.toml'], frps, control):
        with service(['frpc', '-c', 'agent/frpc.toml'], frpc, entry):
            yield entry
        # 中继仍在运行。停企业代理后，该企业的员工入口必须关闭。
        for _ in range(50):
            try:
                with socket.create_connection(('127.0.0.1', int(entry)), timeout=1):
                    time.sleep(.1)
            except ConnectionRefusedError:
                break
        else:
            raise RuntimeError('停用企业代理后仍可连接中继业务端口')


def remote(ctx, entry):
    mobile(ctx, entry, True)
    for path in ['health', 'me', 'csrf', 'members', 'me/sessions']:
        verify(ctx, entry, '/api/v1/' + path, 200, remote=True)
    for path in ['join', 'sessions']:
        verify(ctx, entry, '/api/v1/' + path, 200, 'POST', remote=True)
    verify(ctx, entry, '/api/v1/members/1', 403, 'POST')
    verify(ctx, entry, '/api/v1/settings/ai', 403, 'PUT')
    verify(ctx, entry, '/api/v1/settings/ai/preview', 403, 'POST')
    for noun in ['admin', 'settings', 'bootstrap', 'license', 'devices', 'audit', 'tools', 'me/tools']:
        verify(ctx, entry, '/api/v1/' + noun, 403)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--relay', action='store_true')
    args = parser.parse_args()
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix='jm-loopback-') as directory, \
            ThreadingHTTPServer(('127.0.0.1', 0), Echo) as web:
        tmp = Path(directory)
        ca, ca_key = tmp / 'authority.crt', tmp / 'authority.key'
        csr, crt, key = tmp / 'test.csr', tmp / 'test.crt', tmp / 'test.key'
        def openssl(*args):
            subprocess.run(['openssl', *args], check=True, stderr=subprocess.DEVNULL)

        openssl('req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '1',
                '-subj', '/CN=Local Test Root', '-addext', 'basicConstraints=critical,CA:TRUE',
                '-out', ca, '-keyout', ca_key)
        openssl('req', '-newkey', 'rsa:2048', '-nodes', '-subj', '/CN=127.0.0.1',
                '-out', csr, '-keyout', key)
        extensions = tmp / 'extensions'
        extensions.write_text('subjectAltName=IP:127.0.0.1\nextendedKeyUsage=serverAuth\n')
        openssl('x509', '-req', '-in', csr, '-CA', ca, '-CAkey', ca_key, '-days', '1',
                '-CAcreateserial', '-extfile', extensions, '-out', crt)
        ctx = ssl.create_default_context(cafile=str(ca))
        threading.Thread(target=web.serve_forever, daemon=True).start()
        local = port()
        env = dict(PATH=os.environ['PATH'], HOME=directory, JM_HOST='127.0.0.1',
                   JM_BIND='127.0.0.1', JM_PORT=local, JM_WEB_PORT=str(web.server_port),
                   JM_CERT=str(crt), JM_KEY=str(key))
        with service(['caddy', 'run', '--config', 'agent/Caddyfile'], env, local):
            mobile(ctx, local, False)
            verify(ctx, local, '/api/v1/health', 200)
            verify(ctx, local, '/api/v1/settings', 200)
            verify(ctx, local, '/api/v1/settings/ai', 200)
            if args.relay:
                with relay(env, tmp, ca, ca_key, openssl, extensions) as entry:
                    remote(ctx, entry)
                verify(ctx, local, '/api/v1/health', 200)
                mobile(ctx, local, False)
                print('移动端、TCP 透传、管理路由限制与企业代理停用验证通过')
        web.shutdown()
        print('企业 HTTPS 回环验证通过')


if __name__ == '__main__':
    main()
