// 메일팡 터널(MailPang Tunnel) — 메일팡 데몬의 SMTP 발송용 터널. 변경 내역은 git log.
//   응답 헤더로 처리 위치·결과를 돌려준다(X-MailPang-Version / X-MailPang-Colo / X-MailPang-Error)
//   → 터널을 직접 운영하지 않는 사용자도 자기 서버 로그에서 확인할 수 있다.
//   대상 연결을 웹소켓 수락 전에 해서, 연결 실패를 502 + 사유로 알린다.
//   연결 대상(SMTP 주소·포트)은 호출마다 받는다(?host=&port=). 터널에는 허용 목록만 둔다.
//
// 왜 필요한가: 클라우드 서버의 IP 대역이 스팸 차단 목록(예: Spamhaus SBL)에 올라 있으면
//   회사 메일 서버가 SMTP 접속·로그인을 거부할 수 있다. 그때 Cloudflare를 거쳐 접속한다.
//   단, Cloudflare의 나가는 IP도 여러 사용자가 같이 써서 차단될 수 있다(약 10일 쓴 뒤 차단된 사례).
//   → 가급적 쓰지 않는다. 서버의 임시 공용 IP를 바꾸고(INSTALL.md ⑥), 바꿀 방법이 없을 때만 쓴다.
//   (SMTP가 되는 서버라면 터널 없이 데몬 config에 "tunnel"을 적지 않고 직접 발송)
//
// 동작: 메일팡 데몬 ══ wss(TLS) ══▶ 이 Worker ── TCP ──▶ 회사 SMTP 서버(:465 또는 :587)
//   - 웹소켓으로 받은 바이트를 TCP로, TCP에서 받은 바이트를 웹소켓으로 그대로 넘긴다.
//   - SMTP TLS는 메일팡 데몬이 메일 서버와 직접 맺는다 → Worker는 암호화된 바이트만 본다
//     (비밀번호·메일 내용을 볼 수 없고, 비밀번호를 Worker에 두지 않는다).
//   - 아무나 터널로 쓰지 못하게: Authorization 헤더의 토큰(TUNNEL_TOKEN 시크릿) 확인,
//     연결 대상은 호출하는 쪽이 ?host=&port= 로 보내되 아래 ALLOWED_HOSTS·ALLOWED_PORTS 안에서만 허용.
//   - Worker에는 계정·비밀번호·주소를 저장하지 않는다(모두 호출하는 서버의 config에 있음).
import { connect } from 'cloudflare:sockets';

const VERSION = '1.0.0';
// 연결을 허용하는 메일 서버(SMTP)와 포트. 목록에 없으면 거절 → 아무 곳에나 붙는 터널로 악용되지 않게.
const ALLOWED_HOSTS = new Set([
  'ezsmtp.bizmeka.com',   // 비즈메카
  'smtp.naver.com',       // 네이버
  'smtp.daum.net',        // 다음
  'smtp.kakao.com',       // 카카오
]);
const ALLOWED_PORTS = new Set([465, 587]);

// 길이가 달라도 시간 차로 토큰을 추측하지 못하게 끝까지 비교한다.
function safeEqual(a, b) {
  const ea = new TextEncoder().encode(a || '');
  const eb = new TextEncoder().encode(b || '');
  let diff = ea.length ^ eb.length;
  const n = Math.max(ea.length, eb.length);
  for (let i = 0; i < n; i++) diff |= (ea[i] || 0) ^ (eb[i] || 0);
  return diff === 0 && ea.length > 0;
}

export default {
  async fetch(request, env) {
    const auth = request.headers.get('Authorization') || '';
    const token = auth.startsWith('Bearer ') ? auth.slice(7) : '';
    if (!env.TUNNEL_TOKEN || !safeEqual(token, env.TUNNEL_TOKEN)) {
      return new Response('not found', { status: 404 });
    }
    const colo = (request.cf && request.cf.colo) || '?';
    const info = (extra = {}) => ({ 'X-MailPang-Version': VERSION, 'X-MailPang-Colo': colo, ...extra });
    const url = new URL(request.url);
    const host = (url.searchParams.get('host') || '').toLowerCase();
    const port = Number(url.searchParams.get('port'));
    if (!ALLOWED_HOSTS.has(host) || !ALLOWED_PORTS.has(port)) {
      return new Response('target not allowed', { status: 403, headers: info({ 'X-MailPang-Error': 'target not allowed' }) });
    }
    const TARGET = { hostname: host, port };
    if ((request.headers.get('Upgrade') || '').toLowerCase() !== 'websocket') {
      return new Response(`mailpang-tunnel ${VERSION}`, { status: 426, headers: info() });
    }

    // 대상 연결을 먼저 한다 → 실패하면 웹소켓을 열지 않고 502 + 사유를 돌려준다.
    let socket;
    try {
      socket = connect(TARGET, { secureTransport: 'off', allowHalfOpen: false });
      await socket.opened;
    } catch (e) {
      const msg = String(e && e.message || e).replace(/\s+/g, ' ').slice(0, 200);
      console.log(`[mailpang-tunnel] 대상 연결 실패(${colo}): ${msg}`);
      try { socket && socket.close(); } catch (x) {}
      return new Response('connect failed', { status: 502, headers: info({ 'X-MailPang-Error': `connect failed: ${msg}` }) });
    }

    const [client, server] = Object.values(new WebSocketPair());
    server.accept();
    console.log(`[mailpang-tunnel] 터널 시작(${colo}) ${TARGET.hostname}:${TARGET.port}`);

    const writer = socket.writable.getWriter();
    let closed = false;
    const closeAll = (why) => {
      if (closed) return;
      closed = true;
      console.log(`[mailpang-tunnel] 터널 종료: ${why}`);
      try { server.close(1000, 'done'); } catch (e) {}
      try { socket.close(); } catch (e) {}
    };

    // 웹소켓 → TCP (순서 보장을 위해 쓰기를 차례로 잇는다)
    let chain = Promise.resolve();
    // 바이너리 메시지는 Blob으로 올 수 있다(ArrayBuffer가 아님) → 형식별로 바이트로 바꾼다.
    const toBytes = async (d) => {
      if (typeof d === 'string') return new TextEncoder().encode(d);
      if (d instanceof ArrayBuffer) return new Uint8Array(d);
      if (ArrayBuffer.isView(d)) return new Uint8Array(d.buffer, d.byteOffset, d.byteLength);
      return new Uint8Array(await d.arrayBuffer());   // Blob
    };
    server.addEventListener('message', (ev) => {
      chain = chain.then(async () => writer.write(await toBytes(ev.data))).catch((e) => closeAll(`TCP 쓰기 실패 ${e}`));
    });
    server.addEventListener('close', () => closeAll('웹소켓 닫힘'));
    server.addEventListener('error', () => closeAll('웹소켓 오류'));

    // TCP → 웹소켓
    (async () => {
      const reader = socket.readable.getReader();
      try {
        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          if (value && value.byteLength) server.send(value);
        }
        closeAll('대상이 연결 닫음');
      } catch (e) {
        closeAll(`TCP 읽기 실패 ${e}`);
      }
    })();

    return new Response(null, { status: 101, webSocket: client, headers: info() });
  },
};
