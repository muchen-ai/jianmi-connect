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
        self.end_headers()
        self.wfile.write(b'synthetic')

    do_POST = do_GET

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


def verify(ctx, listen, path, expected, method='GET', remote=False):
    conn = http.client.HTTPSConnection('127.0.0.1', int(listen), context=ctx, timeout=4)
    try:
        conn.request(method, path, headers={'X-Jianmi-Remote': 'client-supplied'})
        response = conn.getresponse()
        if response.status != expected:
            raise ValueError(f'{path} 预期 {expected} 实际 {response.status}')
        if expected == 200 and response.read() != b'synthetic':
            raise ValueError('未收到测试响应')
        if expected == 200 and response.getheader('Test-Remote') != ('1' if remote else 'absent'):
            raise ValueError('入口标记未正确设置')
    finally:
        conn.close()


def relay(ctx, env, tmp, ca, ca_key, openssl, extensions):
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
                     ['frps', '-c', 'relay/frps.toml'], frps, control), service(
                     ['frpc', '-c', 'agent/frpc.toml'], frpc, entry):
        for path in ['health', 'me', 'csrf', 'members', 'me/sessions']:
            verify(ctx, entry, '/api/v1/' + path, 200, remote=True)
        for path in ['join', 'sessions']:
            verify(ctx, entry, '/api/v1/' + path, 200, 'POST', remote=True)
        verify(ctx, entry, '/api/v1/members/1', 403, 'POST')
        for noun in ['admin', 'settings', 'bootstrap', 'license', 'devices', 'audit', 'tools', 'me/tools']:
            verify(ctx, entry, '/api/v1/' + noun, 403)
    verify(ctx, env['JM_PORT'], '/api/v1/health', 200)
    print('TCP 透传、管理路由限制与中继停用验证通过')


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
            verify(ctx, local, '/api/v1/health', 200)
            verify(ctx, local, '/api/v1/settings', 200)
            if args.relay:
                relay(ctx, env, tmp, ca, ca_key, openssl, extensions)
        web.shutdown()
        print('企业 HTTPS 回环验证通过')


if __name__ == '__main__':
    main()
