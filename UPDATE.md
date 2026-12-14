# UPDATE.md — 메일팡 세트 업데이트 안내 (AI 에이전트용)

이 문서는 사용자의 AI 에이전트가 **메일팡 데몬**·**메일팡 터널**을 안전하게 업데이트하기 위한 순서입니다.
사람이 직접 따라 해도 됩니다.

## 꼭 지킬 것
- `config.py`, `client_secret.json`, `token_*.json` 의 **내용을 출력·전송·커밋하지 마세요**(비밀번호·인증 정보).
- 위 파일과 `processed_ids.json`, 로그는 **덮어쓰거나 지우지 마세요**. 바꾸는 것은 아래 "교체할 파일"뿐입니다.
- 각 단계가 실패하면 멈추고 사용자에게 알리세요. 추측으로 진행하지 마세요.

## 메일팡 데몬

교체할 파일: `MailPangDaemon/MailPangDaemon.py`, `MailPangDaemon/smtp_test.py`(SMTP 시험용, 없으면 새로 받기) (버전 안내에 따라 `requirements.txt`)

1. **현재 버전 확인**: `grep MAILPANG_DAEMON_VERSION MailPangDaemon.py`
2. **백업**: `cp MailPangDaemon.py MailPangDaemon.py.<현재버전>.bak`
3. **새 파일 받기**: 이 저장소의 `MailPangDaemon/MailPangDaemon.py`로 교체합니다.
4. **문법 확인**: `python3 -c "import ast;ast.parse(open('MailPangDaemon.py',encoding='utf-8').read())"`
5. **config 변경 확인**: 아래 "버전별 변경 사항"에 config 변경이 있으면 그대로 반영합니다(값은 사용자에게 물어볼 것).
6. **재시작**: 실행 중인 **메일팡 데몬**을 끝내면 cron이 1분 안에 새 버전으로 다시 띄웁니다.
   `pgrep -f "python3 MailPangDaemon.py"`로 PID를 확인한 뒤 그 PID만 `kill` 하세요.
   (`pkill -f` 는 같은 글자를 가진 다른 셸까지 끝낼 수 있어 권하지 않습니다.)
7. **확인**: 1~2분 뒤 `tail -n 30 MailPangDaemon.log` 에서 `메일팡 데몬 v<새 버전> 시작`과 각 계정 `연결 완료`, `메일팡 설정 오류`가 없는지 확인합니다.
8. **되돌리기**(문제가 있을 때): 백업 파일을 `MailPangDaemon.py`로 되돌리고 6번처럼 재시작합니다.

## 메일팡 터널 (쓰는 경우만)

교체할 파일: `MailPangTunnel/worker.js` (`wrangler.toml`은 버전 안내가 있을 때만)

1. 새 `worker.js`로 교체합니다.
2. `MailPangTunnel/` 폴더에서 `npx wrangler deploy` (사용자의 Cloudflare 로그인이 필요합니다. 처음이면 사용자가 `npx wrangler login`을 직접 해야 합니다.)
   `TUNNEL_TOKEN` 시크릿은 그대로 남으므로 다시 넣지 않아도 됩니다.
3. 확인: **메일팡 데몬** 로그에서 다음 발송 때 `경로: 터널 <지역>`이 보이면 정상입니다.
4. 되돌리기: Cloudflare 대시보드 → Workers → mailpang-tunnel → 배포 목록에서 이전 버전으로 롤백.

## 메일팡 (크롬 확장)
- 크롬 웹 스토어가 자동으로 업데이트합니다. 따로 할 일은 없습니다.

## 버전별 변경 사항

| 버전 | 대상 | config 변경 | 내용 |
|---|---|---|---|
| 메일팡 1.0.1 | **메일팡** | 없음 | 스토어 이름 `메일팡 (MailPang)`(한글 검색, 영어 화면은 MailPang), Pang 누른 뒤 처리 시작 전 대기 1초→0.5초. **메일팡 데몬**·**메일팡 터널**은 할 일 없음 |
| 1.0.0 | **메일팡**·**메일팡 데몬**·**메일팡 터널** | 없음 | 정식 버전(베타 종료), **메일팡** 크롬 웹 스토어 공개 |
| 메일팡 0.9.2 | **메일팡** | 없음 | 팝업·안내 페이지 위쪽 버전 표시 삭제, 버전은 정보 페이지 맨 아래에서 확인, 공지사항은 호환 버전을 위로·최근 공지 3개만, 안내 페이지 제목·탭 고정. **메일팡 데몬**·**메일팡 터널**은 할 일 없음 |
| 메일팡 0.9.1 | **메일팡** | 없음 | 크롬 웹 스토어 등록, 사용법에 스토어 링크·준비물, 처음 설치 때 사용법 탭 열기. **메일팡 데몬**·**메일팡 터널**은 할 일 없음 |
| 0.9.0 | **메일팡**·**메일팡 데몬**·**메일팡 터널** | (최초) | 첫 공개 베타 |
