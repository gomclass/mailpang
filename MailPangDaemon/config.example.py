# 메일팡 데몬 설정 예시.
# 이 파일을 같은 폴더에 config.py 로 복사한 뒤 값을 채우세요.
# config.py 에는 비밀번호가 들어가므로 절대 공유·커밋하지 마세요(.gitignore에 들어 있음).

ACCOUNTS_CONFIG = [
    # ── 계정 1: 회사 메일 (받은메일 이관 + 보낸메일 동기화 + 메일팡 발송) ──
    {
        "id": "company",                 # 계정 구분용 이름(로그에 표시). 계정마다 다르게.
        "imap": {
            "host": "imap.example.com",  # 메일 서버 IMAP 주소(SSL, 993 포트)
            "user": "hong@example.com",  # 로그인 아이디
            "pass": "여기에 비밀번호",
        },
        "gmail": {"token_file": "token_main.json"},  # Gmail 인증 토큰 파일 이름(token_*.json 형식 권장)
        "polling_time": 10,              # 검사 주기(초)

        # 받은메일(INBOX의 안 읽은 메일)을 Gmail로 옮긴 뒤 원본 처리
        "success_action": "읽음처리",     # "읽음처리" 또는 "휴지통이동"
        "error_action": "읽음처리",       # 옮기기 실패 시: "읽음처리" / "휴지통이동" / 원본 서버의 메일함 이름(예: "에러메일")

        # 보낸메일 동기화(선택): 원본 서버 보낸메일함 → Gmail 보낸편지함. 쓰지 않으면 두 줄 모두 지우세요.
        "send_success_action": "보낸메일",         # 옮긴 뒤 원본을 이동할 메일함 이름(원본 서버에 미리 만들어 둘 것)
        "send_error_action": "에러메일",           # 실패 시 이동할 메일함 이름

        # 메일팡 발송(선택): Gmail에서 Pang을 누른 초안을 이 계정 SMTP로 보냄. 쓰지 않으면 "pang" 전체를 지우세요.
        "pang": {
            "smtp": {
                "host": "smtp.example.com",  # SMTP 주소
                "security": "ssl",           # "ssl"(465) 또는 "starttls"(587). 다음·카카오는 ssl만 됨
                # "port": 465,               # 보통은 생략(security에 맞춰 자동)
                # "user": "...", "pass": "...",  # 생략하면 위 imap 계정을 그대로 사용
            },
            "from": "홍길동 <hong@example.com>",  # 받는 사람에게 보이는 보낸 사람
            "wait_seconds": 10,          # Pang 뒤 초안이 이 시간(초) 동안 그대로면 발송(편집 중 발송 방지)
            # (옵션, 권장하지 않음) 메일팡 터널. 내 리눅스 서버 IP가 차단되면 임시 공용 IP를 바꾸세요(INSTALL.md ⑥).
            # 메일팡 터널은 차단된 사례가 있어 가급적 쓰지 않습니다. IP를 바꿀 방법이 없을 때만 아래 줄의 주석을 푸세요.
            # "tunnel": {"url": "wss://mailpang-tunnel.<내 계정>.workers.dev", "token": "터널에 넣은 TUNNEL_TOKEN 값"},
        },
    },

    # ── 계정 2: 받은메일 이관만 (예: 네이버) ──
    {
        "id": "naver",
        "imap": {"host": "imap.naver.com", "user": "아이디", "pass": "여기에 비밀번호"},
        "gmail": {"token_file": "token_main.json"},  # 같은 Gmail로 모으면 같은 토큰 파일
        "polling_time": 10,
        "success_action": "휴지통이동",
        "error_action": "휴지통이동",
    },
]
