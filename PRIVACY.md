# 개인정보처리방침 (Privacy Policy)

시행일: 2026-12-10 (최종 수정: 2026-12-23)

이 문서는 **메일팡 세트**(**메일팡** 크롬 확장, **메일팡 데몬**, **메일팡 터널**)가 개인정보를 어떻게 다루는지 설명합니다.
English version is below.

## 요약
- **메일팡 세트 개발자는 어떤 개인정보도 수집·저장·전송받지 않습니다.** 개발자가 운영하는 서버가 없습니다.
- **메일팡**(크롬 확장)은 인터넷으로 아무것도 보내지 않습니다.
- **메일팡 데몬**·**메일팡 터널**은 사용자가 **자기 서버·자기 Cloudflare 계정**에 직접 설치해 운영합니다. 메일과 비밀번호는 사용자의 서버 안에만 있습니다.
- 광고, 분석(애널리틱스), 추적 기능이 없습니다. 개인정보를 판매하거나 제3자에게 넘기지 않습니다.

## 1. 메일팡 (크롬 확장)
| 다루는 것 | 어떻게 쓰나 | 어디에 남나 |
|---|---|---|
| Gmail 작성창 화면(받는 사람 칸, 숨은참조 칸, 저장 표시) | Pang을 누를 때 받는 사람이 있는지 확인하고, 숨은참조에 표시 주소 `pang@pang.invalid`를 넣은 뒤 작성창을 닫습니다. | 사용자의 브라우저 안에서만 처리합니다. 따로 저장하거나 보내지 않습니다. |
| 설정 2개(버튼 켜기/끄기, 버튼 모양) | Pang 버튼을 보일지, 어떤 모양으로 보일지 정합니다. | 그 PC 크롬의 확장 저장소(`chrome.storage.local`)에만 저장합니다. 동기화하지 않습니다. |

- 권한: `storage`(위 설정 저장), `https://mail.google.com/*` 페이지에서만 동작합니다.
- 메일 내용을 읽어 가거나, 외부 서버로 요청을 보내는 코드가 없습니다.
- 초안은 Gmail이 평소처럼 사용자의 Gmail 계정에 저장합니다.

## 2. 메일팡 데몬 (사용자가 직접 설치)
- 사용자가 자기 리눅스 서버에 설치하고, **사용자 자신이 만든 Google OAuth 클라이언트**로 자기 Gmail에 접근합니다.
- 하는 일: 사용자의 메일 서버(IMAP)에서 새 메일을 가져와 Gmail에 넣고, 표시 주소가 있는 Gmail 초안을 읽어 사용자의 메일 서버(SMTP)로 보내고 그 메일 서버의 보낸메일함에 사본을 저장한 뒤 초안을 지우며(설정하면 보낸메일함도 Gmail로 옮깁니다), 문제가 있으면 사용자 자신의 Gmail로 알림 메일을 보냅니다.
- 메일 계정 비밀번호와 Google 인증 토큰은 사용자 서버의 설정 파일에만 저장됩니다. 개발자에게 전송되지 않습니다.
- 로그 파일(`MailPangDaemon.log`)에는 메일 제목 일부, 받는 사람 주소 등이 남을 수 있으며, 사용자 서버에만 있습니다.

## 3. 메일팡 터널 (선택, 사용자가 직접 설치)
- 사용자의 Cloudflare 계정에 배포하는 중계입니다. **메일팡 데몬**과 메일 서버 사이의 암호화(TLS) 연결을 그대로 통과시키므로 메일 내용과 비밀번호를 볼 수 없습니다.
- 접속 기록은 Cloudflare의 정책에 따라 사용자의 Cloudflare 계정에 남을 수 있습니다.

## 4. Chrome 웹 스토어 사용자 데이터 정책
**메일팡**(크롬 확장)이 다루는 정보는 위 1번에 적은 기능(Pang 버튼)에만 쓰이며, Chrome 웹 스토어 사용자 데이터 정책의 **제한적 사용(Limited Use)** 요건을 따릅니다.
사용자 데이터를 판매하거나, 광고에 쓰거나, 사람이 읽거나, 신용 평가·대출 목적에 쓰지 않습니다.

## 5. 문의와 변경
- 문의: https://github.com/gomclass/mailpang/issues
- 이 방침이 바뀌면 이 문서와 **메일팡** 공지사항에 알립니다.

---

# Privacy Policy (English)

Effective date: 2026-12-10 (last updated: 2026-12-23)

This policy covers the **MailPang set**: the **MailPang** Chrome extension, **MailPang Daemon**, and **MailPang Tunnel**.

## Summary
- **The developer collects, stores, or receives no personal data.** The developer operates no servers.
- The **MailPang** extension sends nothing over the network.
- **MailPang Daemon** and **MailPang Tunnel** are installed and run by each user on **their own server and their own Cloudflare account**. Mail and passwords stay on the user's server.
- No ads, analytics, or tracking. No personal data is sold or transferred to third parties.

## 1. MailPang (Chrome extension)
- **Gmail compose window content** (recipient fields, Bcc field, saved indicator): when the user clicks Pang, the extension checks that a recipient exists, adds the marker address `pang@pang.invalid` to Bcc, and closes the compose window. This is processed only inside the user's browser and is not stored or transmitted.
- **Two settings (button on/off, button style)**: stored only in `chrome.storage.local` on that computer (not synced).
- Permissions: `storage`; runs only on `https://mail.google.com/*`. The extension contains no code that sends requests to any external server.

## 2. MailPang Daemon (self-hosted)
- Runs on the user's own Linux server and accesses the user's own Gmail through **an OAuth client the user creates**.
- It moves new mail from the user's mail server (IMAP) into Gmail, reads Gmail drafts marked with the marker address, sends them through the user's mail server (SMTP), saves a copy to that server's Sent folder, deletes the sent drafts (and, if configured, moves sent mail into Gmail), and sends error notices to the user's own Gmail.
- Mail passwords and Google tokens are stored only in configuration files on the user's server and are never sent to the developer. Logs (which may include parts of subjects and recipient addresses) stay on the user's server.

## 3. MailPang Tunnel (optional, self-hosted)
- A relay deployed to the user's own Cloudflare account. It passes the encrypted (TLS) connection between MailPang Daemon and the mail server as-is, so it cannot read mail content or passwords. Cloudflare may keep access logs in the user's account under Cloudflare's own policy.

## 4. Chrome Web Store User Data Policy
The use of information by the **MailPang** extension is limited to the Pang button feature described above and complies with the Chrome Web Store User Data Policy, including the **Limited Use** requirements.
User data is not sold, used for advertising, read by humans, or used for creditworthiness or lending purposes.

## 5. Contact and changes
- Contact: https://github.com/gomclass/mailpang/issues
- Changes to this policy will be posted in this document and in the **MailPang** notices.
