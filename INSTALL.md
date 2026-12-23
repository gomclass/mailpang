# INSTALL.md — 메일팡 세트 첫 설치 가이드

사람이 따라 해도 되고, AI 에이전트에게 맡겨도 됩니다. 맡길 때는 설치·패치 공통 프롬프트(**메일팡** 사용법의 "메일팡 세트 설치 & 패치"와 같음)를 씁니다.
```
https://github.com/gomclass/mailpang 의 메일팡 데몬을 내 서버에 설치하거나 패치해 줘. 서버에 메일팡 데몬이 없으면 INSTALL.md대로 설치하고, 서버에서 시험 메일로 SMTP를 확인한 결과를 알려 줘. 내 리눅스 서버 IP가 차단되어 있으면 INSTALL.md ⑥대로 임시 공용 IP를 바꾸는 방법부터 안내해 주고(바꾸기 전에 나에게 확인), 메일팡 터널은 차단된 사례가 있으니 가급적 쓰지 말고, IP를 바꿀 방법이 없을 때만 나에게 확인하고 구성해 줘. 이미 설치되어 있으면 최신 버전과 내 서버의 메일팡 데몬(메일팡 터널을 쓰면 메일팡 터널도) 버전을 비교해서, 이미 최신이면 아무것도 바꾸지 말고, 업데이트가 있으면 UPDATE.md대로 업데이트해 줘.
```
AI에게 맡길 때도 **로그인·비밀번호 입력·동의 화면은 사용자가 직접** 해야 하는 단계가 있습니다(표시: 👤).

> **AI 에이전트에게**: `config.py`, `client_secret.json`, `token_*.json`의 내용을 출력·전송·커밋하지 마세요.
> 비밀번호·토큰 값은 사용자에게 직접 입력하게 하고, 단계가 실패하면 추측으로 진행하지 말고 멈춰서 알리세요.

---

## 0. 무엇이 필요한가

| 준비물 | 설명 |
|---|---|
| Gmail 계정 | 메일을 모아 볼 곳 |
| 옮겨 올 메일 계정 | 회사 메일·네이버·다음·카카오 등(IMAP 지원) |
| 리눅스 서버 1대 | 24시간 켜져 있어야 함. Python 3.12 이상(Ubuntu 24.04 기본 Python이 3.12). 없으면 **[부록 A. 오라클 클라우드 무료 서버](#부록-a-오라클-클라우드-무료-서버-만들기-)** |
| PC 1대 | 크롬(**메일팡**), Python(Gmail 토큰을 처음 한 번 만들 때) |

설치 순서: **⓪ 크롬 웹 스토어에서 메일팡 → ① 메일 계정 설정 → ② Google 인증 파일 → ③ config 작성 → ④ Gmail 토큰(PC) → ⑤ 서버 설치 → ⑥ (차단됐을 때만) 내 리눅스 서버 IP 변경 → ⑦ 시험**

---

## ⓪ 메일팡 설치 (크롬 웹 스토어) 👤

- [크롬 웹 스토어](https://chromewebstore.google.com/detail/mailpang/pijncpfhjmomifhkceifadejabpnefhp)에서 "**메일팡**(MailPang)"을 설치합니다. 확장은 이 저장소가 아니라 **스토어로만 배포**합니다.
- Gmail을 새로고침하면 작성창의 보내기 버튼 옆에 **Pang** 버튼이 생깁니다.
- 확장만으로는 메일이 나가지 않습니다. Pang 버튼은 초안을 표시해 두고, 실제 발송은 아래에서 설치하는 **메일팡 데몬**이 합니다.

---

## ① 메일 계정에서 IMAP·SMTP 사용 켜기 👤

각 메일 서비스 웹메일의 환경설정에서 **IMAP/SMTP 사용**을 켜 주세요.
**2단계 인증을 쓰는 계정은 일반 비밀번호 대신 "앱 비밀번호(애플리케이션 비밀번호)"** 를 만들어 config에 넣어야 합니다.

| 서비스 | IMAP 주소 | SMTP 주소 | SMTP 보안(security) |
|---|---|---|---|
| 네이버 | `imap.naver.com` | `smtp.naver.com` | `ssl`(465) 또는 `starttls`(587) |
| 다음 | `imap.daum.net` | `smtp.daum.net` | `ssl`(465)만 |
| 카카오 | `imap.kakao.com` | `smtp.kakao.com` | `ssl`(465)만 |
| 비즈메카 | `ezmail.bizmeka.com` | `ezsmtp.bizmeka.com` | `ssl`(465) |
| 그 밖의 회사 메일 | 메일 관리자에게 IMAP/SMTP 주소·포트를 물어보세요 | | |

IMAP은 SSL(993 포트)로 접속합니다.

---

## ② Google 인증 파일(client_secret.json) 만들기 👤

**메일팡 데몬**은 Gmail API로 메일을 넣고(이관), 초안을 읽고, 알림을 보냅니다. 그 허가를 받는 파일입니다.

> Google Cloud 콘솔은 메뉴 이름이 자주 바뀝니다. 아래는 현재 메뉴(**Google 인증 플랫폼**) 기준이고, 괄호 안은 예전 메뉴 이름입니다.
> 메뉴를 못 찾겠으면 콘솔 맨 위 **검색창**에 메뉴 이름(예: "Google 인증 플랫폼", "Gmail API")을 입력하면 바로 갑니다.

**1) 프로젝트 만들기**
1. https://console.cloud.google.com/ 에 **메일을 모을 Gmail 계정**으로 로그인합니다(처음이면 약관 동의).
2. 왼쪽 위 **프로젝트 선택**(로고 옆 상자) → **새 프로젝트** → 이름(예: mailpang) → **만들기**.
3. 만든 뒤 위쪽 프로젝트 상자에 **mailpang이 선택돼 있는지** 확인합니다. 이후 작업은 모두 이 프로젝트에서 합니다.

**2) Gmail API 사용 설정**
1. 검색창에 **Gmail API** 입력 → 결과에서 **Gmail API** 선택
   (또는 왼쪽 메뉴 ☰ → **API 및 서비스 → 라이브러리** → "Gmail API" 검색).
2. **사용** 버튼을 누릅니다. 버튼이 "관리"로 바뀌면 이미 켜진 것입니다.

**3) Google 인증 플랫폼 설정** (예전: OAuth 동의 화면)
1. ☰ → **Google 인증 플랫폼**(또는 검색창에 "Google 인증 플랫폼") → 처음이면 **시작하기**를 누릅니다.
2. 순서대로 입력하고 **만들기**:
   - **앱 정보**: 앱 이름(예: mailpang), 사용자 지원 이메일은 본인 Gmail
   - **대상**: **외부**
   - **연락처 정보**: 본인 Gmail
   - **완료**: Google API 서비스 사용자 데이터 정책에 동의
3. 왼쪽 **대상** 메뉴 → 게시 상태가 **"테스트 중"** 이면 **앱 게시** → **확인**을 눌러 **"프로덕션"** 으로 바꿉니다.
   - "테스트 중" 상태로 두면 **인증이 7일마다 만료**되어 **메일팡 데몬**이 멈춥니다.
   - "앱을 게시하려면 브랜딩 페이지에서 구성을 완료해야 합니다"가 나오고 **앱 게시**를 누를 수 없으면: 왼쪽 **브랜딩** → **앱 이름**·사용자 지원 이메일·개발자 연락처 이메일이 채워져 있는지 확인하고 **저장** → 다시 **대상**.
   - 브랜딩의 **앱 로고는 올리지 마세요.** 로고를 올리면 Google 인증 심사를 받아야 합니다. 홈페이지·개인정보처리방침·승인된 도메인도 비워 두면 됩니다.
   - 본인만 쓰는 앱은 Google 검증(인증 센터)을 받지 않아도 됩니다. 검증 안내가 나와도 그냥 두세요.
   - 프로덕션이면 테스트 사용자는 넣지 않아도 됩니다.
4. **데이터 액세스**(예전: 범위)는 추가하지 않아도 됩니다. **메일팡 데몬**이 로그인 때 필요한 권한을 직접 요청합니다.

**4) OAuth 클라이언트 만들기** (예전: API 및 서비스 → 사용자 인증 정보 → OAuth 클라이언트 ID)
1. **Google 인증 플랫폼 → 클라이언트** → **클라이언트 만들기**.
2. 애플리케이션 유형 **데스크톱 앱**, 이름(예: mailpang-daemon) → **만들기**.
3. 만들어졌다는 창에서 **JSON 다운로드**를 바로 누릅니다.
   - 지금은 **클라이언트 보안 비밀번호를 만들 때만** 전체를 내려받을 수 있습니다. 창을 닫아 버렸다면 그 클라이언트를 지우고 새로 만드는 것이 가장 간단합니다.
4. 내려받은 파일(`client_secret_….json`) 이름을 **`client_secret.json`** 으로 바꿉니다.

**로그인할 때 나오는 화면** (④에서 토큰을 만들 때)
- **"Google에서 확인하지 않은 앱"** 경고 → **고급** → **mailpang(으)로 이동(안전하지 않음)**. 내가 만든 앱이라 괜찮습니다.
- 권한 항목(Gmail 이메일 읽기·작성·전송 등)에 **체크박스**가 나오면 **체크**하고 계속합니다. 체크하지 않으면 **메일팡 데몬**이 Gmail에 접근하지 못합니다.

---

## ③ config.py 작성

1. 이 저장소를 내려받습니다(GitHub의 Code → Download ZIP, 또는 `git clone`).
2. `MailPangDaemon/config.example.py`를 같은 폴더에 **`config.py`** 로 복사합니다.
3. 파일 안 주석을 보며 계정마다 값을 채웁니다.
   - `id`: 계정 이름(로그용, 서로 다르게)
   - `imap`: ①의 IMAP 주소, 아이디, 비밀번호(또는 앱 비밀번호)
   - `gmail.token_file`: 예 `token_main.json` (같은 Gmail로 모으면 모든 계정이 같은 파일)
   - `success_action`/`error_action`: 옮긴 뒤 원본 처리(`읽음처리`/`휴지통이동`/메일함 이름)
   - 보낸메일 동기화를 쓰려면 `send_success_action`·`send_error_action`에 **원본 서버에 미리 만든 메일함 이름**(권장: `보낸메일`·`에러메일`)
     - Gmail로 옮긴 보낸메일은 원본 서버의 이 메일함으로 이동합니다. `보낸메일`은 서버 기본 이름(`보낸편지함`·`보낸메일함`)과 겹치지 않으면서 웹메일·Outlook에서 알아보기 쉽습니다.
     - `Sent`·`Sent Items`·`Sent Messages`·`Sent Mail`은 쓰지 마세요(서버의 기본 보낸메일함으로 잘못 알아볼 수 있습니다).
   - Pang 발송을 쓸 계정에만 `pang`:
     - `smtp.host`/`security`: ①의 표
     - `from`: 받는 사람에게 보일 이름과 주소, 예 `"홍길동 <hong@example.com>"`
     - `tunnel`: 넣지 않습니다(직접 발송). 권장하지 않는 옵션인 **메일팡 터널**(⑥ 6-2)을 쓸 때만 필요합니다.

설정이 틀리면 **메일팡 데몬**이 시작할 때 로그와 Gmail 알림(`[MailPang Error] 메일팡 설정 오류`)으로 무엇이 틀렸는지 알려 줍니다.

---

## ④ Gmail 토큰 만들기 (PC에서 한 번) 👤

토큰을 처음 만들 때 브라우저 로그인이 필요해서, 화면이 있는 **PC에서** 합니다.

1. PC에 Python 3 설치 후: `python -m pip install -r MailPangDaemon/requirements.txt`
2. `MailPangDaemon` 폴더에 `config.py`·`client_secret.json`이 있는지 확인.
3. 그 폴더에서 `python MailPangDaemon.py once` 실행 → 브라우저가 열리면 **메일을 모을 Gmail**로 로그인·허용.
   - 인자를 하나 주면(예: `once`) **1회 실행 모드**입니다. 로그를 화면에 보여 주고, 모든 계정을 **한 번만 처리한 뒤 스스로 종료**합니다.
   - 이 한 번 동안 **메일 이관·Pang 발송이 실제로 일어납니다.** 접속 시험을 겸하는 것이니 그대로 두세요.
4. `run_once 모드: 전체 계정 처리가 완료되어 프로그램을 종료합니다`가 나올 때까지 기다립니다. **중간에 Ctrl+C로 끊지 마세요**(이관 도중 끊길 수 있습니다).
   계정마다 `연결 완료`가 보이면 접속 시험도 통과입니다.
5. 폴더에 생긴 `token_*.json`을 ⑤에서 서버로 옮깁니다.

---

## ⑤ 서버에 메일팡 데몬 설치

아래는 Ubuntu 기준입니다. `<사용자>`는 서버 로그인 아이디(예: ubuntu).

1. **시간대를 한국으로**(매일 새벽 1시 정기 재시작·로그 시각 기준):
   `sudo timedatectl set-timezone Asia/Seoul`
2. **Python 라이브러리 설치**:
   ```
   sudo apt update && sudo apt install -y python3-pip cron
   sudo pip3 install -r requirements.txt --break-system-packages
   ```
   (`--break-system-packages`가 싫다면 가상환경(venv)을 만들어 설치하고, 아래 cron의 `python3`를 그 가상환경의 python 경로로 바꾸세요.)
3. **폴더 만들고 파일 올리기**: 서버에 `~/MailPang/MailPangDaemon/`을 만들고 다음 5개를 올립니다.
   `MailPangDaemon.py`, `smtp_test.py`, `config.py`, `client_secret.json`, `token_*.json`
   예(PC에서): `scp MailPangDaemon.py smtp_test.py config.py client_secret.json token_main.json <사용자>@<서버주소>:MailPang/MailPangDaemon/`
4. **비밀 파일 권한 잠그기**: `chmod 600 ~/MailPang/MailPangDaemon/{config.py,client_secret.json,token_*.json}`
5. **cron 등록**(`crontab -e`로 열어 맨 아래에 한 줄 추가):
   ```
   * * * * * /usr/bin/flock -n /tmp/MailPangDaemon.lock -c "cd /home/<사용자>/MailPang/MailPangDaemon && python3 MailPangDaemon.py"
   ```
   1분마다 확인해서 **메일팡 데몬**이 꺼져 있으면 띄웁니다(이미 돌고 있으면 건너뜀).
6. **확인**(1~2분 뒤): `tail -n 30 ~/MailPang/MailPangDaemon/MailPangDaemon.log`
   - `메일팡 데몬 v<버전> 시작` → 계정마다 `연결 완료`가 보이면 정상입니다.
   - `메일팡 설정 오류`가 보이면 config를 고치고 **메일팡 데몬**을 재시작합니다(아래 "재시작").
7. **SMTP로 시험 메일 1통 보내기**(Pang을 쓸 때만, 계정마다): 내 리눅스 서버 IP가 차단됐는지 여기서 확인합니다.
   ```
   cd ~/MailPang/MailPangDaemon && python3 smtp_test.py <계정 id>
   ```
   config의 `pang` 설정 그대로, **메일팡 데몬**과 같은 발송 코드로 **`pang.from` 주소(자기 자신)에게** 시험 메일을 실제로 보냅니다.
   다른 주소로 받으려면 끝에 주소를 붙입니다(`python3 smtp_test.py <계정 id> me@example.com`). 비밀번호는 출력하지 않습니다.
   - `성공(경로: 직접)` + 받은편지함에 `[MailPang] SMTP 시험 메일` 도착 → 정상입니다. ⑥은 건너뜁니다.
   - `Listed by SBL`·`XBL`, `RBL`, `553`·`554` 같은 거부 → 내 리눅스 서버 IP가 차단된 것 → **⑥대로 임시 공용 IP를 바꿉니다.**
   - 접속 자체가 안 됨 → SMTP 주소·`security`를 먼저 확인하고, 맞으면 ⑥을 봅니다.
   - 로그인 실패(`535` 등) → IP 차단이 아닙니다. 아이디·비밀번호(앱 비밀번호)와 ①의 SMTP 사용 설정을 확인합니다.
   - AI 에이전트: 결과를 사용자에게 먼저 알리고, 차단일 때만 ⑥을 진행하세요. **공용 IP 변경은 되돌릴 수 없으므로 사용자 확인을 받은 뒤** 진행하세요.
   (접속만 보는 확인은 통과해도, 서버에 따라 차단이 실제로 보낼 때 드러나므로 시험 메일로 확인합니다.)

**재시작**: `pgrep -f "python3 MailPangDaemon.py"`로 번호(PID)를 확인하고 `kill <PID>` → cron이 1분 안에 다시 띄웁니다.

---

## ⑥ 내 리눅스 서버 IP가 차단됐을 때

**왜 막히나**: 클라우드 서버의 IP는 다른 사용자가 보낸 스팸 때문에 스팸 차단 목록(Spamhaus SBL 등)에 올라 있을 수 있습니다.
이 목록을 보는 메일 서버는 SMTP 접속을 거부합니다(`553 … Listed by SBL`, `RBL` 등). 내 설정이 틀린 것이 아니라 **IP가 문제**입니다.

**해결**: **6-1대로 임시 공용 IP를 바꾸세요.** 설치할 때뿐 아니라, 잘 쓰다가 나중에 차단됐을 때도 같습니다.
- 같은 오라클 클라우드라도 처음부터 직접 발송이 되는 서버가 있습니다(IP에 따라 다릅니다).
- 개발자의 서버는 IP가 차단 목록에 있어 직접 발송이 거부됐는데, 임시 공용 IP를 바꾼 뒤 **메일팡 터널** 없이 다시 정상으로 발송됐습니다.

### 6-1. 임시 공용 IP 바꾸기 (먼저 할 것) 👤

> **바꾸기 전에 꼭 확인하세요**
> - 지금 IP는 **삭제되어 되돌릴 수 없습니다.** 서버와 파일은 그대로 남습니다.
> - **SSH 접속 주소가 바뀝니다.** 접속 프로그램·스크립트의 주소를 새 IP로 고쳐야 합니다.
> - 같은 서버에서 다른 서비스를 돌리고 있거나 도메인을 연결해 두었다면, 그쪽 주소도 함께 고쳐야 합니다.

오라클 클라우드 기준입니다(메뉴 이름은 바뀔 수 있습니다). 다른 클라우드도 공용 IP를 새로 받으면 됩니다.
1. 콘솔 → **컴퓨트 → 인스턴스** → 내 서버 → **네트워킹** → **기본 VNIC** → **IP 관리**.
2. IPv4 주소의 **편집** → **퍼블릭 IP 없음**을 고르고 저장합니다. (이때 옛 IP가 없어집니다.)
3. 다시 **편집** → **임시 퍼블릭 IP**를 고르고 저장합니다. 새 IP가 나오면 적어 둡니다.
4. 새 IP로 SSH에 접속합니다(처음 접속이라 `yes`를 묻습니다).
5. (**메일팡 터널**을 쓰고 있었다면) `config.py`에서 `tunnel` 줄을 지우고 **메일팡 데몬**을 재시작합니다(⑤의 "재시작"). 그래야 직접 발송으로 바뀝니다.
6. 시험 메일을 보냅니다: `cd ~/MailPang/MailPangDaemon && python3 smtp_test.py <계정 id>` → `성공(경로: 직접)`이면 끝입니다.
   - 또 `Listed by …`로 거부되면 새 IP도 차단된 것입니다. 1~4번을 다시 하고 시험합니다.
7. `tail -n 30 MailPangDaemon.log`에서 계정마다 `연결 완료`를 확인합니다. IP가 바뀔 때 연결이 끊겨 **메일팡 데몬**이 종료될 수 있지만, cron이 1분 안에 다시 띄웁니다.

### 6-2. 메일팡 터널 (옵션, 권장하지 않음)

> **가급적 쓰지 않는 것이 좋습니다 — 약 10일 만에 차단된 사례가 있습니다.** 개발자가 **메일팡 터널**(Cloudflare)로 약 10일 동안 정상으로 보내다가, 그 뒤로는 모두 차단 목록(`Listed by XBL`·`CSS`)으로 거부됐습니다.
> Cloudflare가 밖으로 나갈 때 쓰는 IP는 여러 사용자가 같이 쓰기 때문에 차단 목록에 오를 수 있고, 내가 고르거나 바꿀 수 없습니다. 설치해도 언제 막힐지 알 수 없습니다.
> 개발자도 지금은 쓰지 않고 6-1대로 IP를 바꿔 직접 발송합니다. **6-1로 해결하고, 아래(6-3~6-6)는 IP를 바꿀 방법이 전혀 없을 때만** 진행하세요.

**메일팡 터널**은 내 리눅스 서버 IP 대신 **Cloudflare를 거쳐** 메일 서버에 접속하게 해 줍니다.
비밀번호와 메일 내용은 **메일팡 데몬**과 메일 서버 사이에서 암호화된 채 지나가므로 **메일팡 터널**(Cloudflare)은 볼 수 없습니다.

**비용**: Cloudflare Workers 무료 플랜(하루 요청 10만 건) 안에서 됩니다. 메일 1통 = 요청 1건입니다.

### 6-3. Cloudflare 가입 👤
1. https://dash.cloudflare.com/sign-up 에서 이메일로 가입하고, 받은 메일에서 인증합니다. 도메인은 없어도 됩니다.
2. 왼쪽 메뉴 **Workers & Pages**(또는 Compute → Workers)에 한 번 들어가 둡니다.
   처음이면 **workers.dev 하위 주소**(예: `hong123` → `*.hong123.workers.dev`)를 정하라고 나옵니다. 이것이 **메일팡 터널** 주소의 `<내 계정>` 부분입니다.

### 6-4. 메일팡 터널 배포 (PC에서)
1. https://nodejs.org/ 에서 **LTS** 버전을 설치합니다(설치 후 새 터미널에서 `node -v`로 확인).
2. **메일팡 터널** 토큰(비밀번호 역할의 긴 임의 문자열)을 만듭니다:
   `python -c "import secrets;print(secrets.token_urlsafe(32))"` → 나온 값을 안전한 곳에 적어 둡니다.
3. 저장소의 `MailPangTunnel/` 폴더에서:
   ```
   npx wrangler login                      # 👤 브라우저가 열리면 Cloudflare 로그인·허용
   npx wrangler deploy                     # 끝에 https://mailpang-tunnel.<내 계정>.workers.dev 주소가 나옴
   npx wrangler secret put TUNNEL_TOKEN    # 👤 2번에서 만든 값을 붙여 넣기
   ```
   처음 실행 때 wrangler 설치를 묻으면 `y`. workers.dev 하위 주소를 정하라고 나오면 6-3의 2번처럼 정합니다.
4. 내 회사 SMTP가 `worker.js`의 `ALLOWED_HOSTS`(비즈메카·네이버·다음·카카오)에 없으면 한 줄 추가하고 다시 `npx wrangler deploy`.
   (허용 목록은 남이 이 **메일팡 터널**을 아무 서버에나 붙는 용도로 쓰지 못하게 막는 장치입니다.)

### 6-5. 메일팡 터널 확인
```
curl -i "https://mailpang-tunnel.<내 계정>.workers.dev/?host=smtp.naver.com&port=465"
curl -i -H "Authorization: Bearer <터널 토큰>" "https://mailpang-tunnel.<내 계정>.workers.dev/?host=smtp.naver.com&port=465"
```
- 첫 줄(토큰 없음) → `404` 이면 정상(아무나 못 씀).
- 둘째 줄(토큰 있음) → `426` 과 `X-MailPang-Version: 1.0.0` 이 보이면 정상(웹소켓 전용이라 426이 맞습니다).
- 둘째 줄도 404면 `TUNNEL_TOKEN`이 다르게 들어간 것 → 6-4 3번의 `secret put`을 다시 합니다.

### 6-6. 메일팡 데몬에 연결
1. 서버 `config.py`의 해당 계정 `pang`에 `tunnel`을 넣습니다:
   `"tunnel": {"url": "wss://mailpang-tunnel.<내 계정>.workers.dev", "token": "<터널 토큰>"},` (주소는 `https://`가 아니라 **`wss://`**)
2. 시험 메일을 다시 보냅니다: `python3 smtp_test.py <계정 id>` → `성공(경로: 터널 <지역>)`이 나오고 메일이 오면 성공입니다.
3. **메일팡 데몬**을 재시작합니다(⑤의 "재시작"). 이후 Pang 발송 로그에도 `경로: 터널 <지역>`이 보입니다.

---

## ⑦ 첫 시험 👤

1. **받기**: 옮겨 올 메일 계정으로 테스트 메일을 보내고, 몇 분 안에 Gmail 받은편지함에 들어오는지 확인합니다.
2. **보내기**: Gmail에서 본인의 다른 주소로 새 메일을 쓰고 **Pang**을 누릅니다.
   - 작성창이 닫히고, 몇 초 뒤 상대에게 도착하면 성공입니다.
   - **메일팡 데몬** 로그: `메일팡 발송 성공: … (경로: 직접 또는 터널 <지역>, …)`
   - 보낸 메일은 Gmail 보낸편지함에 남고, 임시보관함의 초안은 지워집니다.

---

## 문제가 생겼을 때

| 증상 | 확인할 것 |
|---|---|
| 로그에 `메일팡 설정 오류` | 메시지대로 config.py를 고치고 재시작 |
| `초기 연결 실패` (IMAP) | IMAP 사용 설정(①), 아이디·비밀번호(2단계 인증이면 앱 비밀번호), IMAP 주소 |
| 7일쯤 지나 Gmail 오류 | Google 인증 플랫폼 → **대상**의 게시 상태가 "테스트 중" → **앱 게시**로 "프로덕션"으로 바꾸고 ④부터 토큰 다시 만들기 |
| 로그인 때 `access_denied` / 권한 부족 오류 | 앱이 "테스트" 상태인데 테스트 사용자에 본인이 없음 → 프로덕션으로 게시. 또는 권한 체크박스를 빠뜨림 → `token_*.json` 지우고 다시 로그인해 체크 |
| Pang 눌러도 안 나감 | **메일팡 데몬** 로그, 그 계정에 `pang` 설정이 있는지, Gmail 임시보관함에 초안이 남아 있는지 |
| `553`·`Listed by`·`SBL`·`XBL`·`RBL` | IP 차단 → **⑥ 6-1대로 임시 공용 IP 바꾸기**. 로그가 `[터널 …]`이면 **메일팡 터널**의 Cloudflare IP가 차단된 것 → 6-1대로 하고 `tunnel` 줄 삭제 |
| `SMTP 연결 실패` | SMTP 주소·`security` 확인. 맞는데도 안 되면 ⑥ |
| `[Import Error]` 메일 | `exe`·`jar` 첨부 등으로 Gmail이 받지 않은 메일입니다. 원래 메일 서버에서 확인하세요(`error_action`에 적은 메일함, `휴지통이동`이면 휴지통) |
| `서버가 STARTTLS를 지원하지 않습니다` | `security`를 `"ssl"`로 |
| `터널 거절 … target not allowed` | `worker.js`의 `ALLOWED_HOSTS`에 SMTP 주소 추가 후 재배포 |
| `[MailPang Error]` 메일 | 메일 안의 단계·사유 확인. 고친 뒤 그 초안을 열어 Pang을 다시 누르면 재시도 |

업데이트 방법은 [UPDATE.md](UPDATE.md)를 보세요.

---

## 부록 A. 오라클 클라우드 무료 서버 만들기 👤

오라클 클라우드의 **Always Free(평생 무료)** 서버로 **메일팡 데몬**을 돌릴 수 있습니다. **메일팡 세트** 개발자도 이 서버를 씁니다.
화면 구성은 자주 바뀌므로 메뉴 이름은 비슷한 것을 찾아 따라가세요.

### A-1. 가입
1. https://www.oracle.com/kr/cloud/free/ → **무료로 시작하기**.
2. 이메일 인증, 이름·주소 입력. **신용카드 본인 확인**이 필요합니다(소액 승인 후 취소, Always Free 범위만 쓰면 요금이 나가지 않습니다).
3. **홈 지역**은 서울(South Korea Central) 또는 춘천(South Korea North)을 고릅니다. **나중에 바꿀 수 없습니다.**

### A-2. 서버(인스턴스) 만들기
1. 콘솔 → **컴퓨트 → 인스턴스 → 인스턴스 생성**.
2. 이미지: **Canonical Ubuntu 24.04** (Minimal도 됩니다).
3. 모양(Shape): **`VM.Standard.E2.1.Micro`**(AMD, **OCPU 1개·메모리 1GB**, "Always Free 적격")로 만듭니다. **메일팡 데몬**에는 충분합니다.
   - Ampere A1도 무료로 표시되지만 **사실상 만들 수 없습니다**(무료 자리가 없어 "Out of capacity"로 실패). A1은 고르지 마세요.
   - 서버 안에서 `nproc` 등으로 보면 **CPU가 2개**로 나옵니다. OCPU 1개 = 물리 코어 1개 = 스레드(vCPU) 2개라서 그렇고, 정상입니다.
4. **네트워킹**: 새 VCN(가상 클라우드 네트워크)·공용 서브넷 기본값을 그대로 두고, **"공용 IPv4 주소 자동 할당"이 켜져 있는지** 확인합니다. 꺼져 있으면 PC에서 접속할 수 없습니다.
   - 방화벽(보안 목록) 포트는 **따로 열 필요가 없습니다.** **메일팡 데몬**은 서버에서 밖으로만 연결하고, 접속용 SSH(22)는 기본으로 열려 있습니다.
5. **SSH 키**: "개인 키 저장"으로 키 파일(`.key`/`.pem`)을 내려받아 잘 보관합니다. **다시 받을 수 없습니다.**
6. 나머지는 기본값으로 **생성**. 몇 분 뒤 상태가 "실행 중"이 되면 **공용 IP 주소**를 적어 둡니다.

### A-3. 접속 (Windows PC 기준)
- Windows 10/11의 터미널(PowerShell)에서: `ssh -i <키 파일 경로> ubuntu@<공용 IP>`
  (처음 접속 때 `yes`.)
- `UNPROTECTED PRIVATE KEY FILE` 같은 **키 파일 권한 경고**로 접속이 안 되면, PowerShell에서 키 파일을 본인만 읽을 수 있게 바꿉니다:
  ```
  icacls "<키 파일 경로>" /inheritance:r
  icacls "<키 파일 경로>" /grant:r "${env:USERNAME}:(R)"
  ```
- 파일 올리기는 `scp`(⑤의 3번) 또는 WinSCP·FileZilla 같은 SFTP 프로그램을 쓰면 됩니다(같은 키 사용).

### A-4. 처음 한 번 할 설정 (서버에서)
```
# 메모리 1GB 서버는 스왑 2GB를 만들어 두면 안정적입니다
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab

# 한국 시간
sudo timedatectl set-timezone Asia/Seoul

# OS 자동 업데이트 후 자동 재시작 켜기 (Ubuntu 기본값은 꺼짐)
echo 'Unattended-Upgrade::Automatic-Reboot "true";' | sudo tee /etc/apt/apt.conf.d/52unattended-upgrades-local

# 업데이트와 필요한 프로그램
sudo apt update && sudo apt upgrade -y
sudo apt install -y python3-pip cron
```
이후 **⑤ 서버에 메일팡 데몬 설치**의 2번부터 이어서 하면 됩니다.

### A-5. 알아 둘 점
- **오라클 IP는 스팸 차단 목록에 올라 있을 수 있습니다.** 회사 SMTP가 거부하면 **⑥ 6-1대로 임시 공용 IP를 바꾸세요.** (IMAP 받기는 보통 문제없습니다.)
- **쉬는 서버 회수**: 오라클 공식 문서는 7일 동안 CPU(95번째 백분위)와 네트워크 사용률이 모두 20% 미만인 Always Free 인스턴스를 회수할 **수 있다**고 안내합니다(메모리 기준은 A1에만 적용). **메일팡 데몬**은 CPU를 거의 쓰지 않으므로 문서상으로는 E2.1.Micro도 대상이 될 수 있습니다.
  다만 실제로는 **메일팡 세트** 개발자의 E2.1.Micro 서버가 비슷한 가벼운 작업만 돌리면서 수개월째 회수되지 않았습니다. 그래도 회수 안내 메일이 오면 다시 만들 수 있도록 **config·토큰 파일은 PC에 따로 보관**해 두세요.
- 보안 업데이트를 자동으로 받으려면: `sudo apt install -y unattended-upgrades` (Ubuntu는 보통 기본으로 켜져 있습니다).
- **자동 재시작(A-4)**: Ubuntu는 보안 업데이트를 자동으로 설치하지만, 커널처럼 **재시작해야 적용되는 패치는 기본 설정에서 재시작 전까지 효과가 없습니다.** A-4의 설정을 켜 두면 재시작이 필요한 패치가 설치된 날에만(매일이 아님) 패치 직후 자동으로 재시작합니다(보통 아침 6~7시 사이).
  재시작 뒤에는 cron이 1분 안에 **메일팡 데몬**을 다시 띄우므로 따로 할 일은 없습니다. 적용 확인: `apt-config dump | grep Automatic-Reboot` → `"true"`.
