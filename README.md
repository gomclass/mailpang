# MailPang (메일팡)

Gmail 하나로 **회사 메일·네이버·카카오(다음) 메일을 받고, 그 주소로 보내기**까지 하게 해 주는 도구입니다.

Gmail의 "다른 계정에서 메일 확인(POP3·Gmailify)"과 "다른 주소에서 메일 보내기(Send as)"가
**2027년 1월에 중단**됩니다. **메일팡 세트**는 이 두 기능을 대신합니다.

- **받기**: 내 메일 서버(IMAP)의 새 메일을 Gmail로 옮깁니다. 보낸메일함도 Gmail 보낸편지함으로 옮길 수 있습니다.
- **보내기**: Gmail 작성창의 **Pang** 버튼을 누르면, 그 메일이 **내 메일 서버(SMTP)로** 발송됩니다.

> **메일팡** 1.0.2, **메일팡 데몬** 1.0.1, **메일팡 터널** 1.0.0. **메일팡**은 **[크롬 웹 스토어](https://chromewebstore.google.com/detail/mailpang/pijncpfhjmomifhkceifadejabpnefhp)** 로 설치하고, **메일팡 데몬**·**메일팡 터널**은 이 저장소에서 설치합니다.

## 구성

**메일팡 세트** = **메일팡**(크롬 확장) + **메일팡 데몬** + **메일팡 터널**(선택)

| 구성 | 폴더 | 하는 일 | 어디서 도나 |
|---|---|---|---|
| **메일팡** (크롬 확장) | [크롬 웹 스토어](https://chromewebstore.google.com/detail/mailpang/pijncpfhjmomifhkceifadejabpnefhp) (이 저장소에는 없음) | Gmail 작성창에 Pang 버튼을 넣고, 누르면 숨은참조에 표시 주소(`pang@pang.invalid`)를 넣어 초안으로 저장 | 내 PC 크롬 |
| **메일팡 데몬** | [`MailPangDaemon/`](MailPangDaemon/) | ① 메일 서버 → Gmail 이관 ② Pang 표시가 된 초안을 찾아 SMTP로 발송하고 보낸메일함에 사본 저장 | 24시간 켜진 리눅스 서버 |
| **메일팡 터널** (선택) | [`MailPangTunnel/`](MailPangTunnel/) | 서버 IP가 스팸 차단 목록에 올라 SMTP가 거부될 때 Cloudflare를 거쳐 접속 | 내 Cloudflare 계정 |

```
Gmail 작성창 ── Pang ──▶ 초안 저장(숨은참조 표시)
   ┌────────────────────────┘
   │  초안 확인
   ▼
메일팡 데몬(서버)
   │  SMTP 발송 (직접, 또는 메일팡 터널 경유 — 암호화는 메일팡 데몬과 메일 서버 사이에서 유지)
   ▼
회사 메일 서버 ──▶ 받는 사람
   └ 보낸메일함 사본 ──▶ 메일팡 데몬이 Gmail 보낸편지함으로 이관
```

## 준비물

- 24시간 켜져 있는 리눅스 서버(Python 3.12 이상). 없으면 오라클 클라우드 무료 서버 — [INSTALL.md 부록 A](INSTALL.md#부록-a-오라클-클라우드-무료-서버-만들기-)
- Google Cloud 프로젝트(무료) — **메일팡 데몬**이 Gmail API를 쓰기 위한 인증 파일
- (SMTP 직접 접속이 막힌 서버라면) Cloudflare 계정(무료) — **메일팡 터널**용

## 설치

> **처음 설치한다면 [INSTALL.md](INSTALL.md)를 따라 하세요.** 메일 서비스별 주소, Google 설정 화면, 서버 명령, 문제 해결까지 단계별로 있습니다. 아래는 요약입니다.

### 1. Gmail API 인증 파일 만들기
1. [Google Cloud Console](https://console.cloud.google.com/)에서 프로젝트를 만들고 **Gmail API**를 사용 설정합니다.
2. **Google 인증 플랫폼**(예전: OAuth 동의 화면) → 시작하기: 대상 "외부"로 만든 뒤, **대상** 메뉴에서 **앱 게시**로 **"프로덕션"** 으로 둡니다.
   ("테스트" 상태면 인증이 7일마다 만료됩니다. 본인만 쓰는 앱은 검증 없이도 사용할 수 있고, 로그인 때 경고 화면이 한 번 나옵니다.)
3. **Google 인증 플랫폼 → 클라이언트 → 클라이언트 만들기 → 데스크톱 앱**을 만들고, 만든 직후 창에서 JSON을 내려받아 `client_secret.json`으로 저장합니다.

### 2. 메일팡 데몬
1. `MailPangDaemon/` 폴더를 서버에 올립니다.
2. 필요한 라이브러리 설치: `pip install -r requirements.txt`
3. `config.example.py`를 `config.py`로 복사해 값을 채웁니다(설명은 파일 안 주석).
   - 처음에는 `"tunnel": {"use": False}`로 둡니다.
4. **Gmail 토큰 만들기**: 로그인 창(브라우저)이 필요하므로 **PC에서 한 번** 실행합니다.
   PC의 같은 폴더에 `config.py`·`client_secret.json`을 두고 `python MailPangDaemon.py once` → 로그인 → 생긴 `token_*.json`을 서버로 복사합니다.
   (`once`처럼 인자를 하나 주면 1회 실행 모드: 화면에 로그를 보여 주고 모든 계정을 한 번 처리한 뒤 스스로 종료합니다. 메일 이관이 실제로 일어나며, 중간에 Ctrl+C로 끊지 마세요.)
5. cron으로 1분마다 실행(이미 실행 중이면 건너뜀):
   ```
   * * * * * /usr/bin/flock -n /tmp/MailPangDaemon.lock -c "cd /home/<사용자>/MailPang/MailPangDaemon && python3 MailPangDaemon.py"
   ```
6. 로그 `MailPangDaemon.log`(5MB×5개 순환)에서 `연결 완료`를 확인합니다. 설정이 틀리면 로그와 Gmail 알림 메일(`[MailPang Error]`)로 알려 줍니다.
7. **시험 메일 1통 보내기**(Pang을 쓸 때만): `python3 smtp_test.py <계정 id>` — 자기 주소로 실제 발송합니다.
   `성공(경로: 직접)`이면 **메일팡 터널**은 필요 없습니다. 서버 IP 차단(`SBL`·`RBL`·`553` 등)으로 실패하면 아래 3번 **메일팡 터널**을 구성합니다.

**메일팡 데몬**은 매일 오전 8시에 한 번 스스로 재시작합니다(cron이 다시 띄움).

### 3. 메일팡 터널 (필요할 때만)
1. `MailPangTunnel/` 폴더에서 Cloudflare에 로그인한 뒤 `npx wrangler deploy`
2. **메일팡 터널** 토큰(긴 임의 문자열)을 넣습니다: `npx wrangler secret put TUNNEL_TOKEN`
3. **메일팡 데몬** `config.py`의 `pang.tunnel`을 `"use": True`, `"url": "wss://mailpang-tunnel.<내 계정>.workers.dev"`, `"token": "<같은 토큰>"`으로 바꾸고, `smtp_test.py`로 다시 시험합니다(`경로: 터널`).
4. 허용된 SMTP 서버만 연결됩니다(`worker.js`의 `ALLOWED_HOSTS`: 비즈메카·네이버·다음·카카오). 다른 서버를 쓰면 여기에 추가 후 다시 배포하세요.

### 4. 메일팡 (크롬 확장)
[크롬 웹 스토어](https://chromewebstore.google.com/detail/mailpang/pijncpfhjmomifhkceifadejabpnefhp)에서 "**메일팡**(MailPang)"을 설치합니다. 확장 코드는 이 저장소에 두지 않습니다.
Gmail을 새로고침하면 작성창에 **Pang** 버튼이 생깁니다.

## 사용법
1. Gmail에서 답장·전달·새 메일을 쓰고 **보내기 대신 Pang**을 누릅니다.
2. 몇 초 뒤 **메일팡 데몬**이 내 메일 서버로 보내고, 초안을 지우고, 보낸편지함에 남깁니다.
3. 실패하면 초안은 그대로 남고 `[MailPang Error]` 메일이 옵니다. 고친 뒤 Pang을 다시 누르면 재시도합니다.

## 버전과 업데이트
- **메일팡**·**메일팡 데몬**·**메일팡 터널**은 각자 버전을 가집니다. 지금은 **메일팡** 1.0.2, **메일팡 데몬** 1.0.1, **메일팡 터널** 1.0.0입니다.
- 업데이트가 나오면 **메일팡** 공지사항으로 알려 드립니다.
- **메일팡 데몬**·**메일팡 터널**은 AI 에이전트로 설치하고 패치합니다([INSTALL.md](INSTALL.md)·[UPDATE.md](UPDATE.md)). 다음 프롬프트 하나로 서버에 없으면 설치하고, 있으면 최신인지 확인해 업데이트가 있을 때만 진행합니다(**메일팡** 사용법의 "메일팡 세트 설치 & 패치"와 같은 프롬프트).
  ```
  https://github.com/gomclass/mailpang 의 메일팡 데몬을 내 서버에 설치하거나 패치해 줘. 서버에 메일팡 데몬이 없으면 INSTALL.md대로 설치하고, 메일팡 터널은 먼저 만들지 말고 서버에서 시험 메일로 SMTP를 확인한 결과를 알려 준 뒤 막혀 있을 때만 구성해 줘. 이미 설치되어 있으면 최신 버전과 내 서버의 메일팡 데몬(메일팡 터널을 쓰면 메일팡 터널도) 버전을 비교해서, 이미 최신이면 아무것도 바꾸지 말고, 업데이트가 있으면 UPDATE.md대로 업데이트해 줘.
  ```

| **메일팡** | **메일팡 데몬** | **메일팡 터널** |
|---|---|---|
| 1.x | 1.x | 1.x |

## 개인정보
개발자는 어떤 개인정보도 수집하지 않습니다. **메일팡**은 인터넷으로 아무것도 보내지 않고, **메일팡 데몬**·**메일팡 터널**은 사용자의 서버·Cloudflare 계정에서만 돕니다. 자세한 내용: [PRIVACY.md](PRIVACY.md)

## 라이선스
[MIT + Commons Clause](LICENSE) — 원작자 gomclass.

- **허용**: 개인·회사원이 자기 메일(업무 메일 포함)에 설치해 쓰는 것, 필요에 맞게 고치는 것, 고친 것을 **무료로** 공유하는 것
- **금지**: **메일팡 세트**나 고친 버전을 **판매**하는 것, **메일팡 세트**로 **유료 서비스**를 하거나 돈을 받고 설치·운영을 대신해 주는 것 등 **메일팡 세트**로 돈을 버는 일

상업적 이용 문의는 GitHub Issues로 남겨 주세요.
