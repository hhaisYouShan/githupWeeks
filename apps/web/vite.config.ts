import { configDefaults, defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';
import { Agent } from 'node:https';
import { connect } from 'node:tls';
import { X509Certificate } from 'node:crypto';

const upstream = 'https://192.168.1.3:8001';
const fingerprint =
  'C3:35:8F:A3:02:BC:43:A5:AF:FE:C7:B2:69:1C:03:3B:74:53:EF:6B:B6:5F:46:AB:61:69:68:9F:FE:CA:60:08';

async function remoteAgent() {
  const { hostname, port } = new URL(upstream);
  // Certificate discovery only. Never send HTTP or credentials on this socket.
  const cert = await new Promise<X509Certificate>((resolve, reject) => {
    const socket = connect({
      host: hostname,
      port: Number(port),
      rejectUnauthorized: false,
    });
    socket.setTimeout(6000, () =>
      socket.destroy(new Error('服务器连接超时，请检查家庭网络')),
    );
    socket.once('error', reject);
    socket.once('close', () => reject(new Error('服务器证书握手已关闭')));
    socket.once('secureConnect', () => {
      try {
        resolve(new X509Certificate(socket.getPeerCertificate().raw));
      } catch (error) {
        reject(error);
      } finally {
        socket.destroy();
      }
    });
  });
  if (cert.fingerprint256 !== fingerprint || !cert.checkIP(hostname)) {
    throw new Error(
      '服务器证书指纹或 IP 不匹配，请通过 SSH 核实证书后更新 vite.config.ts',
    );
  }
  return new Agent({ ca: cert.toString(), rejectUnauthorized: true });
}

export default defineConfig(async ({ command, mode, isPreview }) => {
  const remote = command === 'serve' && !isPreview && mode === 'remote';
  const agent = remote ? await remoteAgent() : undefined;
  if (remote)
    console.warn(
      '【正式数据 · 可读写】',
      upstream,
      '所有修改都会写入 Ubuntu Server',
    );
  return {
    plugins: [
      react(),
      ...(remote
        ? [
            {
              name: 'remote-environment',
              transformIndexHtml: (html: string) =>
                html.replace('<title>', '<title>【正式数据 · 可读写】'),
            },
          ]
        : []),
    ],
    test: { exclude: [...configDefaults.exclude, 'e2e/**'] },
    server: {
      host: '127.0.0.1',
      port: remote ? 5174 : 5173,
      strictPort: true,
      ...(remote ? { cors: false } : {}),
      proxy: {
        '/api': {
          target: remote ? upstream : 'http://127.0.0.1:3001',
          changeOrigin: true,
          secure: true,
          agent,
          ...(remote
            ? {
                bypass(req: import('node:http').IncomingMessage) {
                  const origin = req.headers.origin;
                  if (
                    req.headers.host !== '127.0.0.1:5174' ||
                    (origin && origin !== 'http://127.0.0.1:5174') ||
                    ['cross-site', 'same-site'].includes(
                      req.headers['sec-fetch-site'] as string,
                    )
                  ) {
                    return false;
                  }
                },
              }
            : {}),
        },
      },
    },
  };
});
