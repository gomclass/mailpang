import os, imaplib, base64, socket, sys, time, re, html, json, logging, urllib.parse
import ssl, smtplib, select, struct, threading, hashlib
imaplib._MAXLINE = 10 * 1024 * 1024 # 기본값 2048을 10MB로 상향 (긴 줄이 포함된 메일 처리용)
from datetime import datetime
from logging.handlers import RotatingFileHandler
from email import message_from_bytes
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.header import decode_header, Header
from email.utils import getaddresses, parseaddr, formataddr, formatdate, make_msgid
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from config import ACCOUNTS_CONFIG

# 메일팡 데몬 (MailPang Daemon). 변경 내역은 git log 참조.

MAILPANG_DAEMON_VERSION="1.0.2"
COMMON_CREDENTIALS = "client_secret.json"
# IMAP 소켓과 Gmail API(httplib2: build_http()가 socket.getdefaulttimeout()을 따름) 양쪽에 적용된다.
TIMEOUT = 120
socket.setdefaulttimeout(TIMEOUT)

# 세션 유지 시간(분). 경과하면 그 계정만 IMAP/Gmail 연결을 끊고 재접속한다. 계정(config id)별로 자동조정해 파일에 저장한다.
# - 하루 1번(DAILY_RESTART_HOUR시 정기 재시작으로 다시 뜬 직후): 지난 판정 뒤로 끊김이 없던 계정은 +SESSION_STEP
# - IMAP 연결이 끊기면: 그 계정만 -SESSION_STEP 저장 후 프로그램 종료(cron이 다시 띄움)
SESSION_DEFAULT = 10
SESSION_MIN = 3
SESSION_MAX = 120
SESSION_STEP = 10
SESSION_STATE_FILE = "session_state.json"
# {"last_judged": 마지막 판정 시각, "accounts": {acc_id: {"minutes": 분, "last_cut": 마지막 끊김 시각 또는 ""}}} — main() 시작 시 파일에서 읽는다.
session_state = {}
SESSION_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"   # 글자 순서 = 시간 순서라 그대로 비교한다

# 하루 1번 정기 재시작 시각(시). 이 시각 이후 처음 확인할 때 종료한다(건너뛰지 않게 >= 비교).
# 2026-12-22 8시 → 새벽 1시(사용자 결정). 설정 오류 알림 메일도 이 재시작 때마다 다시 온다.
DAILY_RESTART_HOUR = 1

# 처리 완료 메일의 Message-ID 기록 파일(중복 이관 방지). 계정(config id)별로 최근 N개만 보관한다.
PROCESSED_IDS_FILE = "processed_ids.json"
PROCESSED_IDS_MAX = 100
processed_ids = {}  # {acc_id: [Message-ID, ...]} — main() 시작 시 파일에서 읽어 채운다.

# [원인분석용] 메일 내용 전체 로깅 스위치.
# 제목/본문 깨짐 등 디버깅이 필요할 때만 True로 켠다.
# True면 본문 전문이 MailPangDaemon.log에 남으므로(개인정보) 평소에는 반드시 False 유지.
DUMP_MAIL_CONTENT = False

# 에러 리포트의 '웹메일 바로가기' 버튼용 URL 맵 (IMAP 호스트 -> 웹메일 주소).
# 여기 등록되지 않은 메일 서버는 버튼 자체를 표시하지 않는다.
# (예전에는 비즈메카 URL이 하드코딩돼 있어 네이버/카카오/다음 리포트에도 같은 링크가 나갔다.
#  모르는 서버에 엉뚱한 링크를 붙이느니 버튼을 빼는 쪽이 안전하다)
# 계정을 추가할 때는 config.py의 imap host를 키로 여기에 한 줄 추가하면 된다.
WEBMAIL_URLS = {
    "ezmail.bizmeka.com": "https://ezwebmail.bizmeka.com/mail/list.do",
    "imap.naver.com":     "https://mail.naver.com",
    "imap.kakao.com":     "https://mail.kakao.com",
    "imap.daum.net":      "https://mail.daum.net",
}

# ==========================================
# [설정 구역] 로깅 및 실행 모드 설정
# ==========================================
run_once = len(sys.argv) > 1

logger = logging.getLogger('MailPangDaemon')
logger.setLevel(logging.INFO)
formatter = logging.Formatter('[%(asctime)s] %(message)s', datefmt='%Y-%m-%d %H:%M:%S')

if run_once:
    # 1회성 실행: 화면(콘솔)에만 로그 출력
    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)
else:
    # 무한 루프: 파일에만 로그 출력 (5MB 단위 5개 순환)
    file_handler = RotatingFileHandler('MailPangDaemon.log', maxBytes=5*1024*1024, backupCount=5, encoding='utf-8')
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
# ==========================================

def get_gmail_service(token_filename):
    creds = None
    # modify 권한은 import 뿐만 아니라 메일 발송(send) 권한도 포함합니다.
    scopes = ['https://www.googleapis.com/auth/gmail.modify']
    token_path = token_filename
    
    if os.path.exists(token_path):
        creds = Credentials.from_authorized_user_file(token_path, scopes)
    
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(COMMON_CREDENTIALS, scopes)
            creds = flow.run_local_server(port=0)
        # 임시 파일에 쓰고 원자적으로 교체한다. 바로 open('w')하면 비워진 직후 종료 시 빈 토큰이 남는다.
        tmp_path = token_path + ".tmp"
        with open(tmp_path, 'w') as token:
            token.write(creds.to_json())
            token.flush()
            os.fsync(token.fileno())
        os.replace(tmp_path, token_path)
    
    return build('gmail', 'v1', credentials=creds, static_discovery=False)

# 스팸 메일 등에서 쓰는 비표준 인코딩 이름 → 표준 이름 보정 맵
ENCODING_MAP = {
    'unicode': 'utf-16-be',
    'ms1361': 'cp1361',
    'ks_c_5601-1987': 'cp949',
    'ksc5601': 'cp949',
}
# 위 비표준 charset은 Gmail이 원본 그대로는 못 읽으므로, 이런 제목만 재작성 대상으로 삼는다.
NONSTANDARD_CHARSETS = set(ENCODING_MAP)
# 숫자형 HTML 문자참조(&#40; / &#xAB;)만 매칭. named 엔티티(&amp; &lt; 등)는 제외.
_NUMERIC_ENTITY_RE = re.compile(r'&#(?:x[0-9a-fA-F]+|\d+);')
# RFC2047 인코딩드워드에서 charset 부분만 추출( =?charset?B?...?= )
_ENCODED_WORD_CHARSET_RE = re.compile(r'=\?([^?]+)\?[bBqQ]\?')

def _unescape_numeric_entities(s):
    """숫자형 HTML 문자참조(&#40; · &#xAB;)만 복원한다.
    named 엔티티(&amp; &lt; &gt; 등)는 정상 메일 제목과 충돌 위험이 있어 건드리지 않는다."""
    return _NUMERIC_ENTITY_RE.sub(lambda m: html.unescape(m.group(0)), s)

def message_to_crlf_bytes(msg):
    """메시지를 RFC 5322 규격대로 CRLF 줄바꿈으로 직렬화한다.
    msg.as_bytes()는 기본 policy의 linesep이 '\n'이라 원본 CRLF가 bare LF로 바뀐다.
    (본문 내용 자체는 보존되지만 원본 바이트가 달라지므로 CRLF를 유지한다.)"""
    return msg.as_bytes(policy=msg.policy.clone(linesep='\r\n'))

def subject_needs_rewrite(raw_subject, decoded_subject=None):
    """Gmail이 '원본 그대로'는 제대로 표시하지 못하는 제목인지 판단한다.
    - 비표준 charset(unicode/ms1361/ksc5601 등) 인코딩드워드를 포함하거나
    - 숫자형 HTML 엔티티(&#40; 등)를 포함하면 재작성이 필요.
    그 외 표준 메일은 원본 raw 바이트를 그대로 전송한다(무손실 · 서명 보존).

    decoded_subject: MIME 디코딩만 끝내고 엔티티 복원은 하지 않은 문자열.
      엔티티가 =?UTF-8?B?...?= 안쪽에 숨어 있으면 raw 헤더에는 &#40; 가 보이지 않으므로
      디코딩 결과까지 함께 검사해야 한다."""
    s = str(raw_subject)
    for cs in _ENCODED_WORD_CHARSET_RE.findall(s):
        if cs.strip().lower() in NONSTANDARD_CHARSETS:
            return True
    if _NUMERIC_ENTITY_RE.search(s):
        return True
    return bool(decoded_subject and _NUMERIC_ENTITY_RE.search(str(decoded_subject)))

def _decode_mime_header_raw(text):
    """MIME 인코딩드워드만 디코딩한다(HTML 엔티티는 복원하지 않음).
    재작성 필요 여부 판단용 — 엔티티가 인코딩드워드 안에 숨어 있는지 보려면 이 값이 필요하다."""
    if not text: return "Unknown"
    text_str = str(text)
    decoded = []

    try:
        for part, encoding in decode_header(text_str):
            if isinstance(part, bytes):
                if encoding:
                    encoding = encoding.lower()
                    encoding = ENCODING_MAP.get(encoding, encoding)
                try:
                    decoded.append(part.decode(encoding or 'utf-8', errors='replace'))
                except LookupError:
                    # 파이썬이 지원하지 않는 알 수 없는 인코딩일 경우 무시하고 utf-8로 강제 시도
                    decoded.append(part.decode('utf-8', errors='replace'))
            else:
                decoded.append(str(part))
    except:
        return text_str
    return "".join(decoded)

def decode_mime_header(text):
    """MIME 인코딩된 헤더를 한글 텍스트로 변환하는 공통 함수.
    named 엔티티는 그대로 두고 숫자형 문자참조만 복원한다(정상 제목 변형 방지)."""
    return _unescape_numeric_entities(_decode_mime_header_raw(text))

def log_mail_content(acc_id, uid, email_msg, raw_subject, subject, raw_sender, sender):
    """[원인분석용] 메일의 원본 헤더/디코딩 결과/본문 전체를 로그에 상세 기록한다.
    제목·본문 깨짐(charset/인코딩) 원인 파악을 위해 raw 값과 charset 정보를 함께 남긴다."""
    try:
        lines = []
        lines.append(f"[{acc_id}] ===== 메일 내용 덤프 시작 (UID: {uid}) =====")
        lines.append(f"[{acc_id}] Raw Subject 헤더 : {raw_subject!r}")
        lines.append(f"[{acc_id}] 디코딩 Subject   : {subject}")
        lines.append(f"[{acc_id}] Raw From 헤더    : {raw_sender!r}")
        lines.append(f"[{acc_id}] 디코딩 From      : {sender}")
        lines.append(f"[{acc_id}] Date             : {email_msg.get('Date', '')}")
        lines.append(f"[{acc_id}] Content-Type     : {email_msg.get('Content-Type', '')}")
        lines.append(f"[{acc_id}] Content-Transfer-Encoding: {email_msg.get('Content-Transfer-Encoding', '')}")

        part_index = 0
        for part in email_msg.walk():
            ctype = part.get_content_type()
            charset = part.get_content_charset()
            cte = part.get('Content-Transfer-Encoding', '')
            disp = part.get_content_disposition()
            if part.is_multipart():
                lines.append(f"[{acc_id}] --- part#{part_index} (multipart) type={ctype}")
                part_index += 1
                continue
            lines.append(f"[{acc_id}] --- part#{part_index} type={ctype} charset={charset} cte={cte} disp={disp}")
            if ctype.startswith('text/') and disp != 'attachment':
                try:
                    payload = part.get_payload(decode=True)
                    if payload is not None:
                        text = payload.decode(charset or 'utf-8', errors='replace')
                    else:
                        text = str(part.get_payload())
                    lines.append(f"[{acc_id}] 본문(part#{part_index}) ↓↓↓\n{text}\n[{acc_id}] 본문(part#{part_index}) ↑↑↑")
                except Exception as be:
                    lines.append(f"[{acc_id}] 본문 디코딩 실패(part#{part_index}): {be}")
            else:
                lines.append(f"[{acc_id}] (첨부/비텍스트 파트: filename={part.get_filename()}, 본문 생략)")
            part_index += 1
        lines.append(f"[{acc_id}] ===== 메일 내용 덤프 끝 (UID: {uid}) =====")
        logger.info("\n".join(lines))
    except Exception as e:
        logger.error(f"[{acc_id}] 메일 내용 덤프 실패(UID: {uid}): {e}")

def get_trash_folder(server):
    """IMAP 서버의 휴지통 폴더명을 자동 탐색합니다."""
    try:
        status, response = server.list()
        if status == 'OK':
            # 1. \Trash 플래그가 있는 폴더 찾기
            for line in response:
                if not line: continue
                line_str = line.decode('ascii', errors='ignore')
                if '\\Trash' in line_str:
                    match = re.search(r'("[^"]+"|\S+)$', line_str.strip())
                    if match:
                        return match.group(1).strip('"')
            # 2. 플래그가 없다면 이름(Trash)으로 유추
            for line in response:
                if not line: continue
                line_str = line.decode('ascii', errors='ignore')
                match = re.search(r'("[^"]+"|\S+)$', line_str.strip())
                if match and match.group(1).strip('"').lower() == 'trash':
                    return match.group(1).strip('"')
    except Exception:
        pass
    return "Trash"

# 기존 error_action 값. 이 외의 값은 원본 서버의 메일함 이름으로 본다.
BUILTIN_ACTIONS = ("읽음처리", "휴지통이동")

def imap_utf7_encode(name):
    """메일함 이름을 IMAP 수정 UTF-7(RFC 3501 5.1.3)로 변환한다. 예: '보낸편지함' -> '&vPSwuNO4ycDVaA-'.
    ASCII 출력 문자는 그대로('&'만 '&-'), 그 외는 UTF-16BE를 base64(','로 '/' 대체, 패딩 없음)로 감싼다."""
    out, buf = [], ""
    def flush():
        b64 = base64.b64encode(buf.encode('utf-16-be')).decode().rstrip('=').replace('/', ',')
        out.append('&' + b64 + '-')
    for ch in name:
        if 0x20 <= ord(ch) <= 0x7e:
            if buf:
                flush(); buf = ""
            out.append('&-' if ch == '&' else ch)
        else:
            buf += ch
    if buf:
        flush()
    return "".join(out)

def list_folders(server):
    """[(플래그 문자열, 서버상 메일함 이름), ...]. 이름은 서버 표기(수정 UTF-7) 그대로."""
    result = []
    status, response = server.list()
    if status != 'OK':
        return result
    for line in response:
        if not line: continue
        line_str = line.decode('ascii', errors='ignore') if isinstance(line, bytes) else str(line)
        match = re.search(r'("[^"]+"|\S+)$', line_str.strip())
        if match:
            result.append((line_str, match.group(1).strip('"')))
    return result

def get_sent_folder(folders):
    """보낸메일함 이름. \\Sent 플래그 우선, 없으면 흔한 이름으로 유추, 그래도 없으면 None."""
    for flags, name in folders:
        if '\\Sent' in flags:
            return name
    for flags, name in folders:
        if name.lower() in ('sent', 'sent messages', 'sent items', 'sent mail'):
            return name
    return None

def find_folder(folders, display_name):
    """설정에 적은 메일함 이름(한글 가능)을 서버상 이름으로 찾는다. 없으면 None."""
    encoded = imap_utf7_encode(display_name)
    for _, name in folders:
        if name == encoded or name == display_name:
            return name
    return None

def move_to_folder(server, uid, folder):
    """현재 선택된 메일함의 uid를 folder(서버상 이름)로 옮긴다. \\Seen -> COPY -> \\Deleted -> EXPUNGE.
    (비즈메카는 MOVE 미지원) 메일은 Gmail에서 읽으므로 옮긴 사본은 읽음 상태로 둔다
    (COPY는 플래그를 그대로 가져가므로 복사 전에 원본을 읽음 처리).
    COPY 실패 시 원본은 읽음 표시만 남고 False."""
    server.uid('STORE', uid, '+FLAGS', '(\\Seen)')
    copy_status, _ = server.uid('COPY', uid, f'"{folder}"')
    if copy_status != 'OK':
        return False
    server.uid('STORE', uid, '+FLAGS', '(\\Deleted)')
    server.expunge()
    return True

def get_webmail_url(imap_host):
    """계정 IMAP 호스트에 맞는 웹메일 URL. 등록되지 않은 호스트면 None(버튼을 붙이지 않는다)."""
    return WEBMAIL_URLS.get((imap_host or "").strip().lower())

def send_error_report(service, my_email, uid, subject, sender, reason, acc_id, webmail_url=None,
                      title_prefix="[Import Error]", heading="⚠️ Gmail Import 에러 리포트", sender_label="발신"):
    """에러 발생 시 클릭 가능한 링크가 포함된 HTML 리포트 발송

    webmail_url이 None이면 '웹메일 바로가기' 버튼을 넣지 않는다.
    (WEBMAIL_URLS에 등록되지 않은 메일 서버. 아무 링크나 붙이면 엉뚱한 곳으로 보내게 된다)
    title_prefix: 받은메일은 기본값, 보낸메일은 '[Import Error][보낸메일]'.
    """
    
    # 전달받은 subject, sender는 메일 추출 시 1차 디코딩되지만, 안전을 위해 한 번 더 처리
    pretty_subject = decode_mime_header(subject)
    pretty_sender = decode_mime_header(sender)

    # HTML 리포트 본문 삽입용: HTML 주입 방지를 위해 이스케이프 (헤더/로그용 pretty_* 는 원문 유지)
    safe_subject = html.escape(pretty_subject)
    safe_sender = html.escape(pretty_sender)
    safe_reason = html.escape(str(reason))

    # 메일 객체 생성 (HTML을 지원하기 위해 MIMEMultipart 사용)
    msg = MIMEMultipart('alternative')
    # 지메일 목록에서도 한글로 보이도록 제목도 인코딩하여 설정
    msg['Subject'] = Header(f"{title_prefix} {pretty_subject}", 'utf-8').encode()
    msg['To'] = my_email
    msg['From'] = my_email

    # 웹메일 바로가기 버튼: URL을 아는 계정(비즈메카)일 때만 붙인다.
    # URL 이스케이프는 값의 출처가 우리 상수라 지금은 불필요하지만, 리포트 본문 삽입값은
    # 모두 이스케이프한다는 HTML 주입 방지 규칙과 결을 맞춰 유지한다.
    button_html = ""
    if webmail_url:
        safe_webmail_url = html.escape(webmail_url, quote=True)
        button_html = f'''<br>
        <a href="{safe_webmail_url}" style="background-color: #1a73e8; color: white; padding: 12px 24px; text-decoration: none; border-radius: 4px; font-weight: bold; display: inline-block;">웹메일 바로가기</a>'''

    # [수정] HTML 서식: 항목 열 너비 증가 및 스타일 보강
    html_content = f"""
    <html>
      <body style="font-family: sans-serif;">
        <h3 style="color: #d93025;">{html.escape(heading)}</h3>
        <table style="border-collapse: collapse; width: 100%; max-width: 600px; table-layout: fixed; border: 1px solid #000000;">
          <colgroup><col style="width: 25%;"><col style="width: 75%;"></colgroup>
          <tr><td style="border: 1px solid #000000; padding: 10px; background: #fafafa; font-weight: bold;">제목</td><td style="border: 1px solid #000000; padding: 10px;">{safe_subject}</td></tr>
          <tr><td style="border: 1px solid #000000; padding: 10px; background: #fafafa; font-weight: bold;">{html.escape(sender_label)}</td><td style="border: 1px solid #000000; padding: 10px;">{safe_sender}</td></tr>
          <tr><td style="border: 1px solid #000000; padding: 10px; background: #fafafa; font-weight: bold; color: #d93025;">사유</td><td style="border: 1px solid #000000; padding: 10px; color: #d93025;">{safe_reason}</td></tr>
        </table>
        {button_html}
      </body>
    </html>
    """
    
    msg.attach(MIMEText(html_content, 'html', 'utf-8'))
    
    raw = base64.urlsafe_b64encode(message_to_crlf_bytes(msg)).decode()
    
    # [변경 포인트] import_() 대신 send() 사용
    try:
        service.users().messages().send(
            userId='me', 
            body={'raw': raw}
        ).execute()
        logger.info(f"[{acc_id}] - 에러 리포트 발송 완료(Subject: {pretty_subject[:20]}...)")
    except Exception as e:
        logger.error(f"[{acc_id}] !!! 에러 리포트 발송 실패: {e}")

def _saved_time(value):
    """저장된 시각이 형식에 맞으면 그대로, 아니면 빈 문자열."""
    try:
        return datetime.strptime(value, SESSION_TIME_FORMAT).strftime(SESSION_TIME_FORMAT)
    except (TypeError, ValueError):
        return ""

def load_session_state():
    """session_state.json을 읽어 설정에 있는 모든 계정의 상태를 만든다. 없거나 틀린 값은 기본값(판정 시각은 지금)."""
    data = {}
    if os.path.exists(SESSION_STATE_FILE):
        try:
            with open(SESSION_STATE_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
            if not isinstance(data, dict):
                raise ValueError("최상위가 dict가 아님")
        except Exception as e:
            logger.warning(f"{SESSION_STATE_FILE} 읽기 실패, 기본값({SESSION_DEFAULT}분)으로 시작합니다: {e}")
            data = {}
    saved_accounts = data.get("accounts")
    saved_accounts = saved_accounts if isinstance(saved_accounts, dict) else {}
    accounts = {}
    for config in ACCOUNTS_CONFIG:
        saved = saved_accounts.get(config["id"])
        saved = saved if isinstance(saved, dict) else {}
        minutes = saved.get("minutes")
        if type(minutes) is not int:
            minutes = SESSION_DEFAULT
        accounts[config["id"]] = {"minutes": max(SESSION_MIN, min(minutes, SESSION_MAX)),
                                  "last_cut": _saved_time(saved.get("last_cut"))}
    return {"last_judged": _saved_time(data.get("last_judged")) or datetime.now().strftime(SESSION_TIME_FORMAT),
            "accounts": accounts}

def is_daily_due():
    """오늘 DAILY_RESTART_HOUR시가 지났고, 그 뒤로 아직 판정하지 않았으면 True."""
    now = datetime.now()
    due = now.replace(hour=DAILY_RESTART_HOUR, minute=0, second=0, microsecond=0)
    return now >= due and session_state["last_judged"] < due.strftime(SESSION_TIME_FORMAT)

def save_session_state():
    temp_file = SESSION_STATE_FILE + ".tmp"
    try:
        with open(temp_file, 'w', encoding='utf-8') as f:
            json.dump(session_state, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp_file, SESSION_STATE_FILE)
    except Exception as e:
        logger.warning(f"{SESSION_STATE_FILE} 저장 실패: {e}")

def judge_sessions():
    """하루 1번: 지난 판정 뒤로 끊김이 없던 계정은 세션 유지 시간을 늘린다."""
    since = session_state["last_judged"]
    for acc_id, st in session_state["accounts"].items():
        old = st["minutes"]
        if st["last_cut"] >= since:
            logger.info(f"[{acc_id}] 세션 유지 시간 {old}분 그대로({st['last_cut']}에 끊김)")
        else:
            st["minutes"] = min(old + SESSION_STEP, SESSION_MAX)
            logger.info(f"[{acc_id}] 세션 유지 시간 {old}분 → {st['minutes']}분({since} 이후 끊김 없음)")
    session_state["last_judged"] = datetime.now().strftime(SESSION_TIME_FORMAT)

def shorten_session_if_cut(conn):
    """처리 중 오류가 IMAP 끊김 때문이면 그 계정의 세션 유지 시간을 줄여 저장한다.
    Gmail API 오류(IMAP은 살아 있음)와 접속 후 SESSION_MIN분 안의 끊김(세션 길이와 무관)은 줄이지 않는다."""
    elapsed = (time.time() - conn["session_start"]) / 60
    try:
        if conn["server"].noop()[0] == "OK":
            return
    except Exception:
        pass
    acc_id = conn["acc_id"]
    if elapsed < SESSION_MIN:
        logger.info(f"[{acc_id}] IMAP 끊김(접속 {elapsed:.1f}분 뒤): {SESSION_MIN}분 안이라 세션 유지 시간은 그대로 둡니다.")
        return
    st = session_state["accounts"][acc_id]
    old = st["minutes"]
    st["minutes"] = max(old - SESSION_STEP, SESSION_MIN)
    st["last_cut"] = datetime.now().strftime(SESSION_TIME_FORMAT)
    save_session_state()
    logger.info(f"[{acc_id}] IMAP 끊김(접속 {elapsed:.1f}분 뒤): 세션 유지 시간 {old}분 → {st['minutes']}분")

def load_processed_ids():
    """processed_ids.json -> {acc_id: [Message-ID, ...]} (오래된 것이 앞). 없거나 깨졌으면 빈 dict."""
    if not os.path.exists(PROCESSED_IDS_FILE):
        return {}
    try:
        with open(PROCESSED_IDS_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("최상위가 dict가 아님")
        return {k: [x for x in v if isinstance(x, str)][-PROCESSED_IDS_MAX:]
                for k, v in data.items() if isinstance(v, list)}
    except Exception as e:
        logger.warning(f"{PROCESSED_IDS_FILE} 읽기 실패, 빈 기록으로 시작합니다: {e}")
        return {}

def remember_processed_id(acc_id, message_id):
    """계정별 최근 PROCESSED_IDS_MAX개만 남기고 파일에 원자적으로 저장한다."""
    ids = processed_ids.setdefault(acc_id, [])
    if message_id in ids:
        ids.remove(message_id)
    ids.append(message_id)
    del ids[:-PROCESSED_IDS_MAX]
    temp_file = PROCESSED_IDS_FILE + ".tmp"
    try:
        with open(temp_file, 'w', encoding='utf-8') as f:
            json.dump(processed_ids, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())  # 전원 차단·강제 리셋 대비
        os.replace(temp_file, PROCESSED_IDS_FILE)
    except Exception as e:
        # 기록 실패로 이관 자체를 멈추지는 않는다(메모리 기록은 유지되어 이번 실행 동안은 유효).
        logger.error(f"[{acc_id}] {PROCESSED_IDS_FILE} 저장 실패: {e}")

def apply_success_action(server, uid, acc_id, trash_folder, success_action, label, info):
    """import 완료(또는 이미 이관된 중복) 메일의 원본 후처리.
    label: 로그 구분(성공/중복스킵), info: 제목·UID·Message-ID 요약 문자열."""
    if success_action == "휴지통이동":
        copy_status, _ = server.uid('COPY', uid, f'"{trash_folder}"')
        if copy_status == 'OK':
            server.uid('STORE', uid, '+FLAGS', '(\\Deleted)')
            server.expunge()
            logger.info(f"[{acc_id}] - {label}(휴지통 이동): {info}")
            return
        # 복사 실패 시 읽음 처리로 대체
        server.uid('STORE', uid, '+FLAGS', '(\\Seen)')
        logger.warning(f"[{acc_id}] - {label}(휴지통 복사 실패로 읽음 처리만 됨): {info}")
    elif success_action == "읽음처리":
        server.uid('STORE', uid, '+FLAGS', '(\\Seen)')
        logger.info(f"[{acc_id}] - {label}(읽음 처리): {info}")

def process_unread(server, service, acc_id, my_email, trash_folder, success_action, error_action, webmail_url=None,
                   error_folder=None):
    """INBOX에서 읽지 않은 메일을 검색하여 처리합니다.
    error_folder: error_action이 메일함 이름일 때 그 서버상 이름. main()에서 확인 후 넘긴다."""
    try:
        server.select("INBOX")
        status, messages = server.uid('SEARCH', 'UNSEEN')
    except Exception as e:
        logger.error(f"[{acc_id}] SEARCH UNREAD 실패: {e}")
        raise
        
    if status != 'OK' or not messages[0]:
        return
        
    msg_uids = messages[0].split()[:3]
    
    for uid_bytes in msg_uids:
        uid = uid_bytes.decode()
        raw_content = None
        email_msg = None
        subject = ""
        sender = ""

        try:
            # 1. 메일 데이터 가져오기 (FETCH)
            # BODY.PEEK[]를 사용하여 메일을 읽을 때 서버에서 자동으로 읽음 처리되는 것을 방지합니다.
            status, msg_data = server.uid('FETCH', uid, '(BODY.PEEK[])')
            if status != 'OK':
                logger.warning(f"[{acc_id}] UID {uid} FETCH 실패, 건너뜁니다.")
                continue
                
            for response_part in msg_data:
                if isinstance(response_part, tuple):
                    raw_content = response_part[1]
                    
            if not raw_content:
                logger.warning(f"[{acc_id}] UID {uid} 내용이 비어있어 건너뜁니다.")
                continue
                
            email_msg = message_from_bytes(raw_content)
            raw_subject = email_msg.get('Subject', '')
            # 엔티티 복원 전(decoded_subject)과 복원 후(subject)를 모두 확보한다.
            # 복원 후 값만으로는 '원래 엔티티가 있었는지'를 알 수 없어 재작성 판정이 불가능하다.
            decoded_subject = _decode_mime_header_raw(raw_subject)
            subject = _unescape_numeric_entities(decoded_subject)
            raw_sender = email_msg.get('From', '')
            sender = decode_mime_header(raw_sender)
            message_id = (email_msg.get('Message-ID') or '').strip()
            info = f"{subject[:40]} (UID: {uid}, Message-ID: {message_id or '없음'})"

            # 이미 이관한 Message-ID면 import 없이 원본 후처리만 한다(중복 이관 방지).
            # Message-ID가 없는 메일은 판정 근거가 없어 종전대로 처리한다.
            if message_id and message_id in processed_ids.get(acc_id, []):
                apply_success_action(server, uid, acc_id, trash_folder, success_action, "중복 스킵(이미 이관됨)", info)
                continue

            # [원인분석용] 제목/본문 깨짐 원인 파악을 위해 메일 내용 전체를 로그에 기록
            # (평소엔 DUMP_MAIL_CONTENT=False 로 비활성화)
            if DUMP_MAIL_CONTENT:
                log_mail_content(acc_id, uid, email_msg, raw_subject, subject, raw_sender, sender)

            # 제목 재작성이 필요한 '비표준' 메일만 파싱·재직렬화하고,
            # 표준 메일은 원본 raw 바이트를 그대로 전송한다(바이트 무손실 · DKIM/서명 보존).
            if subject_needs_rewrite(raw_subject, decoded_subject) and 'Subject' in email_msg:
                email_msg.replace_header('Subject', Header(subject, 'utf-8').encode())
                modified_raw_content = message_to_crlf_bytes(email_msg)
            else:
                modified_raw_content = raw_content

            # 2. Gmail로 가져오기 (Import)
            try:
                encoded_raw = base64.urlsafe_b64encode(modified_raw_content).decode()
                
                request = service.users().messages().import_(
                    userId='me',
                    internalDateSource='dateHeader',
                    neverMarkSpam=True,  # 스팸/의심(피싱) 분류 판정을 무시하여 '의심 메시지' 배너 방지
                    body={'raw': encoded_raw, 'labelIds': ['INBOX', 'UNREAD']}
                )
                request.uri += '&processForFilters=true'
                request.execute()
                # import 성공 즉시 기록한다. 이후 휴지통 이동이 실패하거나 프로세스가 죽어도
                # 다음 처리에서 같은 메일을 다시 import하지 않도록.
                if message_id:
                    remember_processed_id(acc_id, message_id)
                
            except HttpError as e:
                # Gmail API가 반환한 특정 오류 처리
                if e.resp.status == 400: # 복구 불가능한 '불량 메일' 오류
                    reason = e._get_reason()
                    logger.info(f"[{acc_id}] - 스킵(불량메일): {info} 이유: {reason}")
                    
                    try:
                        send_error_report(service, my_email, uid, subject, sender, reason, acc_id, webmail_url)
                    except Exception as report_err:
                        logger.error(f"[{acc_id}]   [!] 에러 리포트 발송 실패: {report_err}")
                    
                    # 불량 메일은 재시도하지 않도록 error_action 수행
                    if error_action == "읽음처리":
                        server.uid('STORE', uid, '+FLAGS', '(\\Seen)')
                        logger.info(f"[{acc_id}] - 불량 메일 읽음 처리 완료.")
                    elif error_action == "휴지통이동":
                        copy_status, _ = server.uid('COPY', uid, f'"{trash_folder}"')
                        if copy_status == 'OK':
                            server.uid('STORE', uid, '+FLAGS', '(\\Deleted)')
                            server.expunge()
                            logger.info(f"[{acc_id}] - 불량 메일 휴지통 이동 완료.")
                        else:
                            # COPY 실패 시 읽음 처리로 대체(success_action 경로와 동일 방침).
                            # 폴백이 없으면 메일이 UNSEEN으로 남아 SEARCH UNSEEN에 매번 다시 걸리고,
                            # cron 1분 주기로 import 재실패 + 에러 리포트 재발송이 무한 반복된다.
                            server.uid('STORE', uid, '+FLAGS', '(\\Seen)')
                            logger.warning(f"[{acc_id}] - 불량 메일 휴지통 복사 실패로 읽음 처리만 됨.")
                    elif error_folder:
                        # 메일함 이름 지정(예: 에러편지함). 이동 실패 시 위와 같은 이유로 읽음 처리.
                        if move_to_folder(server, uid, error_folder):
                            logger.info(f"[{acc_id}] - 불량 메일 '{error_action}' 이동 완료.")
                        else:
                            server.uid('STORE', uid, '+FLAGS', '(\\Seen)')
                            logger.warning(f"[{acc_id}] - 불량 메일 '{error_action}' 복사 실패로 읽음 처리만 됨.")

                    continue # 다음 메일로 넘어감
                else:
                    # 400 외 다른 HTTP 오류(5xx 등)는 일시적일 수 있으므로,
                    # 예외를 상위로 보내 프로그램을 종료하고 재시도하도록 함
                    raise

            # 3. 가져오기 성공 시 원본 서버에서 후처리 (success_action)
            apply_success_action(server, uid, acc_id, trash_folder, success_action, "성공", info)
                
        except Exception as e:
            # FETCH, Import(HttpError 400 제외), success_action 등 모든 단계의 오류를 여기서 잡음
            # Broken pipe 같은 연결 오류도 여기에 해당됨
            # 오류 발생 시 상위로 예외를 전달하여 main 루프에서 프로그램을 종료하도록 함
            mid = (email_msg.get('Message-ID') or '').strip() if email_msg is not None else ''
            logger.error(f"[{acc_id}] 메일(UID: {uid}, Message-ID: {mid or '없음'}) 처리 중 오류 발생. 상위로 전달: {e}")
            raise # main()의 except 블록으로 예외를 전달

def process_sent(server, service, acc_id, my_email, sent, webmail_url=None):
    """원본 서버 보낸메일함의 메일을 Gmail 보낸편지함(SENT)으로 이관한다.
    sent: main()이 확인한 {"folder", "success_folder", "success_name", "error_folder", "error_name"}.
    처리한 메일은 보낸메일함에서 다른 메일함으로 옮겨지므로, 보낸메일함에 남은 메일 = 미처리 메일이다."""
    record_key = f"{acc_id}:sent"   # 받은메일 기록과 분리
    try:
        server.select(f'"{sent["folder"]}"')
        status, messages = server.uid('SEARCH', 'UNDELETED')
    except Exception as e:
        logger.error(f"[{acc_id}] 보낸메일함 SEARCH 실패: {e}")
        raise

    if status != 'OK' or not messages[0]:
        return

    for uid_bytes in messages[0].split()[:3]:
        uid = uid_bytes.decode()
        if (acc_id, uid) in sent_move_failed:
            continue   # 이번 실행에서 이동 실패한 메일은 재처리하지 않는다(리포트·import 반복 방지)
        email_msg = None
        try:
            status, msg_data = server.uid('FETCH', uid, '(BODY.PEEK[])')
            if status != 'OK':
                logger.warning(f"[{acc_id}] 보낸메일 UID {uid} FETCH 실패, 건너뜁니다.")
                continue
            raw_content = None
            for response_part in msg_data:
                if isinstance(response_part, tuple):
                    raw_content = response_part[1]
            if not raw_content:
                logger.warning(f"[{acc_id}] 보낸메일 UID {uid} 내용이 비어있어 건너뜁니다.")
                continue

            email_msg = message_from_bytes(raw_content)
            raw_subject = email_msg.get('Subject', '')
            decoded_subject = _decode_mime_header_raw(raw_subject)
            subject = _unescape_numeric_entities(decoded_subject)
            sender = decode_mime_header(email_msg.get('From', ''))
            message_id = (email_msg.get('Message-ID') or '').strip()
            info = f"{subject[:40]} (보낸메일 UID: {uid}, Message-ID: {message_id or '없음'})"

            def move(folder, name, label):
                if move_to_folder(server, uid, folder):
                    logger.info(f"[{acc_id}] - {label}('{name}' 이동): {info}")
                else:
                    # 보낸메일은 읽음 처리로 대체할 수 없다(검색 기준이 아님). 이번 실행 동안은 건너뛴다.
                    sent_move_failed.add((acc_id, uid))
                    logger.warning(f"[{acc_id}] - {label}('{name}' 복사 실패, 보낸메일함에 남김): {info}")

            # 이미 이관한 메일(이전에 import 후 이동만 실패한 경우 등)은 이동만 한다.
            if message_id and message_id in processed_ids.get(record_key, []):
                move(sent["success_folder"], sent["success_name"], "보낸메일 중복 스킵(이미 이관됨)")
                continue

            if DUMP_MAIL_CONTENT:
                log_mail_content(acc_id, uid, email_msg, raw_subject, subject, email_msg.get('From', ''), sender)

            if subject_needs_rewrite(raw_subject, decoded_subject) and 'Subject' in email_msg:
                email_msg.replace_header('Subject', Header(subject, 'utf-8').encode())
                modified_raw_content = message_to_crlf_bytes(email_msg)
            else:
                modified_raw_content = raw_content

            try:
                request = service.users().messages().import_(
                    userId='me',
                    internalDateSource='dateHeader',
                    neverMarkSpam=True,
                    body={'raw': base64.urlsafe_b64encode(modified_raw_content).decode(), 'labelIds': ['SENT']}
                )
                request.uri += '&processForFilters=true'
                request.execute()
                if message_id:
                    remember_processed_id(record_key, message_id)
            except HttpError as e:
                if e.resp.status == 400:
                    reason = e._get_reason()
                    logger.info(f"[{acc_id}] - 보낸메일 스킵(불량메일): {info} 이유: {reason}")
                    try:
                        send_error_report(service, my_email, uid, subject, sender, reason, acc_id, webmail_url,
                                          title_prefix="[Import Error][보낸메일]")
                    except Exception as report_err:
                        logger.error(f"[{acc_id}]   [!] 에러 리포트 발송 실패: {report_err}")
                    move(sent["error_folder"], sent["error_name"], "보낸메일 불량")
                    continue
                raise

            move(sent["success_folder"], sent["success_name"], "보낸메일 성공")

        except Exception as e:
            mid = (email_msg.get('Message-ID') or '').strip() if email_msg is not None else ''
            logger.error(f"[{acc_id}] 보낸메일(UID: {uid}, Message-ID: {mid or '없음'}) 처리 중 오류 발생. 상위로 전달: {e}")
            raise

# 이번 실행 동안 메일함 이동(COPY)에 실패한 보낸메일 {(acc_id, uid)}. 재시작하면 다시 시도한다.
sent_move_failed = set()

def setup_folders(server, config, acc_id):
    """계정 설정의 메일함 이름을 확인한다. -> (error_action, error_folder, sent)
    - error_action이 메일함 이름인데 없으면 '읽음처리'로 대체.
    - send_success_action이 없으면 sent=None(보낸메일 동기화 꺼짐 — 기존 설정과 동일).
      보낸메일함·대상 메일함 중 하나라도 없으면 에러 로그 후 그 계정만 끈다."""
    error_action = config.get("error_action", "읽음처리")
    send_success = config.get("send_success_action")
    send_error = config.get("send_error_action")
    if error_action in BUILTIN_ACTIONS and not send_success and not send_error:
        return error_action, None, None   # 기존 설정: LIST 조회도 하지 않는다

    folders = list_folders(server)
    error_folder = None
    if error_action not in BUILTIN_ACTIONS:
        error_folder = find_folder(folders, error_action)
        if not error_folder:
            logger.error(f"[{acc_id}] error_action 메일함 '{error_action}'이(가) 서버에 없어 '읽음처리'로 대체합니다.")
            error_action = "읽음처리"

    sent = None
    if send_success or send_error:
        sent_folder = get_sent_folder(folders)
        success_folder = find_folder(folders, send_success) if send_success else None
        err_folder = find_folder(folders, send_error) if send_error else None
        problems = []
        if not sent_folder: problems.append("보낸메일함(\\Sent)을 찾지 못함")
        if not success_folder:
            problems.append(f"send_success_action 메일함 '{send_success}' 없음" if send_success else "send_success_action 설정 없음")
        if not err_folder:
            problems.append(f"send_error_action 메일함 '{send_error}' 없음" if send_error else "send_error_action 설정 없음")
        if problems:
            logger.error(f"[{acc_id}] 보낸메일 동기화를 끕니다: {', '.join(problems)}")
        else:
            sent = {"folder": sent_folder,
                    "success_folder": success_folder, "success_name": send_success,
                    "error_folder": err_folder, "error_name": send_error}
            logger.info(f"[{acc_id}] 보낸메일 동기화 켜짐.")   # 재접속마다 찍히므로 짧게
    return error_action, error_folder, sent

# ==========================================
# 메일팡(MailPang) 발송
# ==========================================
# 크롬 확장 MailPang이 숨은참조에 표시 주소(PANG_BCC, 고정)를 넣고 초안으로 저장하면,
# 여기서 그 초안을 찾아 회사 SMTP로 보낸다.
#   Gmail 초안 → (표시 주소 제거, 보낸사람 교체) → SMTP 발송 → 원본 서버 보낸메일함에 사본 저장(IMAP APPEND)
#   → Gmail 초안 삭제. 실패하면 초안은 그대로 두고 Gmail로 [MailPang Error] 알림.
# 클라우드 서버 IP가 스팸 차단 목록(예: Spamhaus SBL)에 올라 회사 SMTP가 접속·로그인을 거부하면
# → pang.tunnel(메일팡 터널, Cloudflare Worker)을 거쳐 접속한다. SMTP가 되는 서버면 tunnel을 적지 않는다(직접 발송).
#   SMTP TLS는 이 프로그램이 메일 서버와 직접 맺으므로 터널은 암호화된 바이트만 옮긴다(비밀번호·내용을 볼 수 없음).

PANG_BCC = "pang@pang.invalid"   # 확장이 숨은참조에 넣는 표시 주소(고정, 확장 content.js PANG_ADDR과 같아야 함)
PANG_SMTP_PORTS = {"ssl": 465, "starttls": 587}
PANG_MAX_PER_CHECK = 3          # 한 번 검사에 보내는 최대 초안 수
# SMTP 재시도 2가지가 아래 두 값을 같이 쓴다(최대 시도 횟수·간격). 마지막 실패 뒤에는 기다리지 않음 -> 각각 최대 대기 12초
#  ① 연결 실패: Cloudflare 지점에 따라 터널 연결이 가끔 실패
#  ② 차단 목록 거부: 연결은 됐는데 메일 서버가 접속 IP를 스팸 차단 목록(Spamhaus XBL·CSS 등)으로 거부.
#     터널(Cloudflare)의 나가는 IP는 여러 사용자가 같이 쓰고 연결마다 바뀌므로, 새로 연결하면 목록에 없는 IP가 걸릴 수 있다.
PANG_CONNECT_TRIES = 5          # 최대 시도 횟수
PANG_RETRY_WAIT = 3             # 실패 후 다음 시도까지 대기(초)
PANG_BLOCKLIST_MARKS = ("listed by", "spamhaus")   # 거부 응답에 이 글자가 있으면 차단 목록 거부로 본다(소문자 비교)
pang_seen = {}                  # {(acc_id, draft_id): (gmail message id, 그 버전을 처음 본 시각)} — 변경 대기용(재시작하면 다시 대기, 무해)
# 실패한 초안 버전(Gmail message id)은 processed_ids.json의 "<계정>:pang_failed"에 남긴다(재시작해도 재시도·재알림 안 함).
# 같은 내용 재발송 차단: 발송 후 Gmail 웹 임시보관함에 지워진 초안이 남아 보이고, 그걸 클릭하면 Gmail이 같은 내용을
# 새 초안(새 message id)으로 다시 저장한다 → 초안 버전 기록으로는 못 막음. 그래서 내용 지문(제목·받는 사람·본문·첨부)을
# "<계정>:pang_recent"에 "발송시각|지문"으로 남기고, PANG_DUP_SECONDS 안에 같은 지문이면 보내지 않고 초안만 지운 뒤 알린다.
PANG_DUP_SECONDS = 600


class _WSTunnel:
    """Cloudflare Worker 웹소켓 터널에 붙는 최소 클라이언트(wss, 바이너리 프레임). 표준 라이브러리만 사용."""

    def __init__(self, url, token, host, port, timeout):
        m = re.fullmatch(r'wss://([^/:]+)(?::(\d+))?(/.*)?', url.strip())
        if not m:
            raise ValueError(f"tunnel url 형식 오류(wss://만 허용): {url}")
        tunnel_host, tunnel_port, path = m.group(1), int(m.group(2) or 443), (m.group(3) or "/")
        raw = socket.create_connection((tunnel_host, tunnel_port), timeout=timeout)
        self.sock = ssl.create_default_context().wrap_socket(raw, server_hostname=tunnel_host)
        key = base64.b64encode(os.urandom(16)).decode()
        query = urllib.parse.urlencode({"host": host, "port": port})
        req = (f"GET {path}?{query} HTTP/1.1\r\nHost: {tunnel_host}\r\n"
               f"Upgrade: websocket\r\nConnection: Upgrade\r\n"
               f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n"
               f"Authorization: Bearer {token}\r\nUser-Agent: MailPangDaemon/{MAILPANG_DAEMON_VERSION}\r\n\r\n")
        self.sock.sendall(req.encode())
        head = b""
        while b"\r\n\r\n" not in head:
            c = self.sock.recv(1)
            if not c:
                raise ConnectionError("터널 연결이 끊김(핸드셰이크)")
            head += c
            if len(head) > 8192:
                raise ConnectionError("터널 응답 헤더가 너무 김")
        lines = head.decode(errors="replace").split("\r\n")
        status = lines[0]
        headers = {}
        for ln in lines[1:]:
            if ":" in ln:
                k, v = ln.split(":", 1)
                headers[k.strip().lower()] = v.strip()
        # 터널이 알려 주는 처리 위치(Cloudflare 데이터센터)·버전·오류 사유
        self.colo = headers.get("x-mailpang-colo", "?")
        self.version = headers.get("x-mailpang-version", "?")
        if " 101 " not in status:
            err = headers.get("x-mailpang-error", "")
            raise ConnectionError(f"터널 거절({self.colo}): {status}" + (f" - {err}" if err else ""))

    def _recv_exact(self, n):
        buf = b""
        while len(buf) < n:
            c = self.sock.recv(n - len(buf))
            if not c:
                raise ConnectionError("터널 연결이 끊김")
            buf += c
        return buf

    def send(self, data, opcode=0x2):
        n = len(data)
        hdr = bytes([0x80 | opcode])
        if n < 126:
            hdr += bytes([0x80 | n])
        elif n < 65536:
            hdr += bytes([0x80 | 126]) + struct.pack(">H", n)
        else:
            hdr += bytes([0x80 | 127]) + struct.pack(">Q", n)
        mask = os.urandom(4)
        masked = bytes(b ^ mask[i & 3] for i, b in enumerate(data))
        self.sock.sendall(hdr + mask + masked)

    def recv(self):
        """데이터 프레임 내용. 닫힘이면 b''."""
        while True:
            b1, b2 = self._recv_exact(2)
            opcode, n = b1 & 0x0F, b2 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._recv_exact(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._recv_exact(8))[0]
            mask = self._recv_exact(4) if b2 & 0x80 else None
            payload = self._recv_exact(n) if n else b""
            if mask:
                payload = bytes(b ^ mask[i & 3] for i, b in enumerate(payload))
            if opcode == 0x8:
                return b""
            if opcode == 0x9:
                self.send(payload, opcode=0xA)
                continue
            if opcode in (0x0, 0x1, 0x2):
                if payload:
                    return payload

    def close(self):
        try:
            self.send(b"", opcode=0x8)
        except Exception:
            pass
        try:
            self.sock.close()
        except Exception:
            pass


def _open_tunnel_socket(tunnel, host, port, timeout, trace=None):
    """터널 웹소켓을 열고, 일반 TCP 소켓처럼 쓰는 한쪽 끝을 돌려준다.
    바이트 펌프는 스레드 하나가 select로 양방향을 모두 처리한다(SSL 소켓을 두 스레드가 동시에 쓰지 않게)."""
    ws = _WSTunnel(tunnel["url"], tunnel["token"], host, port, timeout)
    if trace is not None:
        trace["route"] = f"터널 {ws.colo}"
    local, remote = socket.socketpair()

    def pump():
        try:
            while True:
                if ws.sock.pending():
                    readable = [ws.sock]
                else:
                    readable, _, _ = select.select([local, ws.sock], [], [], TIMEOUT)
                    if not readable:
                        break   # 양쪽 모두 TIMEOUT 동안 조용함
                if local in readable:
                    d = local.recv(65536)
                    if not d:
                        break
                    ws.send(d)
                if ws.sock in readable:
                    d = ws.recv()
                    if not d:
                        break
                    local.sendall(d)
        except Exception:
            pass
        ws.close()
        try:
            local.close()
        except Exception:
            pass

    threading.Thread(target=pump, daemon=True).start()
    remote.settimeout(timeout)
    return remote


def _make_smtp_classes(tunnel, trace=None):
    """tunnel이 있으면 터널을 거쳐 접속하는 SMTP/SMTP_SSL 클래스, 없으면 표준 클래스."""
    if not tunnel:
        return smtplib.SMTP, smtplib.SMTP_SSL

    class TunnelSMTP(smtplib.SMTP):
        def _get_socket(self, host, port, timeout):
            return _open_tunnel_socket(tunnel, host, port, timeout, trace)

    class TunnelSMTP_SSL(smtplib.SMTP_SSL):
        def _get_socket(self, host, port, timeout):
            s = _open_tunnel_socket(tunnel, host, port, timeout, trace)
            return self.context.wrap_socket(s, server_hostname=host)

    return TunnelSMTP, TunnelSMTP_SSL


def pang_tunnel_config(pang):
    """pang.tunnel 설정 -> 쓸 터널 dict(url·token) 또는 None(직접 발송).
    - tunnel이 없으면 직접 발송, 있으면 터널 사용(선택 항목).
    - tunnel이 있는데 url·token이 비어 있으면 조용히 직접 보내지 않고 설정 오류로 멈춘다.
    - 1.0.1까지의 "use"도 받는다: False면 직접 발송, True는 없는 것과 같다."""
    tunnel = pang.get("tunnel")
    if tunnel is None:
        return None
    if not isinstance(tunnel, dict):
        raise ValueError('pang.tunnel은 {"url": …, "token": …} 모양이어야 합니다. 메일팡 터널을 쓰지 않으면 tunnel 줄을 지우세요.')
    if tunnel.get("use") is False:
        return None
    if not tunnel.get("url") or not tunnel.get("token"):
        raise ValueError('pang.tunnel의 url 또는 token이 비어 있습니다. 메일팡 터널을 쓰지 않으면 tunnel 줄을 지우세요.')
    return tunnel


def check_pang_config(pang):
    """계정의 pang 설정을 시작할 때 미리 검사한다 -> 문제 목록(쉬운 말). 비어 있으면 정상.
    Pang을 눌러야 오류를 알게 되는 일을 막기 위함(범용 사용자는 설정을 틀리기 쉽다)."""
    if not isinstance(pang, dict):
        return ['"pang"은 { … } 모양이어야 합니다.']
    problems = []
    try:
        tunnel = pang_tunnel_config(pang)
        if tunnel and not str(tunnel["url"]).startswith("wss://"):
            problems.append('pang.tunnel.url은 wss:// 로 시작해야 합니다.')
    except ValueError as e:
        problems.append(str(e))
    smtp = pang.get("smtp")
    if not isinstance(smtp, dict) or not smtp.get("host"):
        problems.append('pang.smtp.host(회사 SMTP 주소, 예: "smtp.example.com")를 적어 주세요.')
    else:
        security = str(smtp.get("security") or "ssl").lower()
        if security not in PANG_SMTP_PORTS:
            problems.append(f'pang.smtp.security는 "ssl" 또는 "starttls"여야 합니다(지금: {smtp.get("security")!r}).')
        if smtp.get("port") is not None and not str(smtp.get("port")).isdigit():
            problems.append(f'pang.smtp.port는 숫자여야 합니다(지금: {smtp.get("port")!r}). 보통은 비워 두면 됩니다.')
    from_addr = parseaddr(str(pang.get("from") or ""))[1]
    if "@" not in from_addr:
        problems.append('pang.from(보내는 사람, 예: "홍길동 <hong@example.com>")을 적어 주세요.')
    wait = pang.get("wait_seconds", 10)
    if isinstance(wait, bool) or not isinstance(wait, (int, float)) or wait < 0:
        problems.append(f'pang.wait_seconds는 0 이상의 숫자여야 합니다(지금: {wait!r}).')
    return problems


def _is_blocklist_reject(e):
    """메일 서버가 접속 IP를 스팸 차단 목록으로 거부한 오류인지(예: 553 [Sniper]Listed by XBL ... spamhaus)."""
    text = str(e).lower()
    return any(m in text for m in PANG_BLOCKLIST_MARKS)


def pang_smtp_send(pang, imap_cfg, envelope_from, recipients, raw_bytes):
    """SMTP로 발송 -> (일부 거부된 받는 사람 dict, 경로 '터널 ICN'/'직접').
    전부 거부되거나 연결·로그인 실패면 예외(메시지에 경로 포함).
    차단 목록 거부면 새로 연결해 PANG_CONNECT_TRIES번까지 다시 시도(PANG_RETRY_WAIT초 간격)."""
    for attempt in range(1, PANG_CONNECT_TRIES + 1):
        try:
            return _pang_smtp_send_once(pang, imap_cfg, envelope_from, recipients, raw_bytes)
        except RuntimeError as e:
            if attempt >= PANG_CONNECT_TRIES or not _is_blocklist_reject(e):
                raise
            logger.warning(f"SMTP 차단 목록 거부({attempt}/{PANG_CONNECT_TRIES}) — "
                           f"{PANG_RETRY_WAIT}초 뒤 새로 연결해 다시 시도: {e}")
            time.sleep(PANG_RETRY_WAIT)


def _pang_smtp_send_once(pang, imap_cfg, envelope_from, recipients, raw_bytes):
    """연결(PANG_CONNECT_TRIES번 재시도)~로그인~발송 1회."""
    smtp_cfg = pang["smtp"]
    security = (smtp_cfg.get("security") or "ssl").lower()
    if security not in PANG_SMTP_PORTS:
        raise ValueError(f"pang.smtp.security는 ssl 또는 starttls: {security}")
    host = smtp_cfg["host"]
    port = int(smtp_cfg.get("port") or PANG_SMTP_PORTS[security])
    tunnel = pang_tunnel_config(pang)
    base_route = "터널" if tunnel else "직접"
    trace = {"route": base_route}
    SMTP, SMTP_SSL = _make_smtp_classes(tunnel, trace)
    ctx = ssl.create_default_context()

    last_err = None
    for attempt in range(1, PANG_CONNECT_TRIES + 1):
        s = None
        try:
            if security == "ssl":
                s = SMTP_SSL(host, port, timeout=TIMEOUT, context=ctx)
            else:
                s = SMTP(host, port, timeout=TIMEOUT)
                s.ehlo()
                if not s.has_extn("starttls"):
                    # 서버가 STARTTLS를 안 한다고 분명히 답함 → 다시 시도해도 같다. 바로 멈추고 설정 안내.
                    s.close()
                    raise ValueError(f"{host}:{port} 서버가 STARTTLS를 지원하지 않습니다. "
                                     f"config의 pang.smtp.security를 \"ssl\"로 바꿔 보세요(포트 465).")
                s.starttls(context=ctx)
            break
        except (OSError, smtplib.SMTPException) as e:
            if s is not None:
                try:
                    s.close()   # 연결 도중 실패(예: STARTTLS 협상 실패) → 열린 연결을 닫고 다시 시도
                except Exception:
                    pass
            last_err = e
            logger.warning(f"SMTP 연결 실패({attempt}/{PANG_CONNECT_TRIES}, {trace['route']}) {host}:{port}: {e}")
            trace["route"] = base_route
            if attempt < PANG_CONNECT_TRIES:
                time.sleep(PANG_RETRY_WAIT)
    else:
        raise ConnectionError(f"SMTP 연결 실패 {host}:{port}: {last_err}")

    try:
        s.ehlo()
        # 일부 서버는 EHLO 목록에 AUTH를 안 보여도 LOGIN을 받는다 → 없으면 LOGIN으로 시도
        if not s.has_extn("auth"):
            s.esmtp_features["auth"] = "LOGIN"
        s.login(smtp_cfg.get("user") or imap_cfg["user"], smtp_cfg.get("pass") or imap_cfg["pass"])
        refused = s.sendmail(envelope_from, recipients, raw_bytes)
    except Exception as e:
        raise RuntimeError(f"[{trace['route']}] {e}") from e
    finally:
        try:
            s.quit()
        except Exception:
            try:
                s.close()
            except Exception:
                pass
    return refused, trace["route"]


def _addr_list(msg, header):
    return [(n, a) for n, a in getaddresses(msg.get_all(header, [])) if a]


def build_pang_messages(raw, pang):
    """Gmail 초안 원문 → (발송용 bytes, 보낸메일함 사본 bytes, 받는 사람 주소 목록, 표시용 정보).
    - 숨은참조에서 표시 주소(PANG_BCC) 제거. 표시 주소가 없으면 None(발송 대상 아님).
    - 보낸사람을 pang.from 으로 교체, Date·Message-ID가 없으면 새로 만든다.
    - 발송용은 Bcc 헤더를 빼고(수신자에게 숨은참조가 보이면 안 됨), 사본은 남은 숨은참조를 유지."""
    pang_addr = PANG_BCC
    msg = message_from_bytes(raw)

    bcc = _addr_list(msg, "Bcc")
    if not any(a.strip().lower() == pang_addr for _, a in bcc):
        return None
    bcc_rest = [(n, a) for n, a in bcc if a.strip().lower() != pang_addr]
    to, cc = _addr_list(msg, "To"), _addr_list(msg, "Cc")
    recipients = []
    for _, a in to + cc + bcc_rest:
        if a.lower() not in (r.lower() for r in recipients):
            recipients.append(a)

    from_name, from_addr = parseaddr(pang["from"])
    if not from_addr:
        raise ValueError(f"pang.from 형식 오류: {pang['from']}")
    for h in ("From", "Sender", "Bcc", "Date", "X-Gm-Original-To"):
        del msg[h]
    msg["From"] = formataddr((from_name, from_addr), charset="utf-8")
    msg["Date"] = formatdate(localtime=True)
    if not msg.get("Message-ID"):
        msg["Message-ID"] = make_msgid(domain=from_addr.split("@")[-1])
    send_bytes = message_to_crlf_bytes(msg)

    if bcc_rest:
        msg["Bcc"] = ", ".join(formataddr((n, a), charset="utf-8") for n, a in bcc_rest)
    copy_bytes = message_to_crlf_bytes(msg)

    info = {
        "subject": decode_mime_header(msg.get("Subject", "")),
        "to": ", ".join(recipients),
        "message_id": (msg.get("Message-ID") or "").strip(),
        "from_addr": from_addr,
    }
    return send_bytes, copy_bytes, recipients, info


def pang_fingerprint(raw):
    """초안 내용 지문: 제목 + 받는 사람(받는사람·참조·숨은참조) + 본문 글자(공백 무시) + 첨부(이름·내용 해시).
    Gmail이 다시 저장하면 MIME 경계·줄바꿈·Message-ID는 바뀔 수 있어 그런 것은 넣지 않는다."""
    msg = message_from_bytes(raw)
    subject = decode_mime_header(msg.get("Subject", "")).strip()
    rcpts = sorted({a.strip().lower() for h in ("To", "Cc", "Bcc") for _, a in _addr_list(msg, h) if a.strip()})
    plain, htmls, atts = [], [], []
    for part in msg.walk():
        if part.is_multipart():
            continue
        payload = part.get_payload(decode=True) or b""
        filename = part.get_filename()
        ctype = part.get_content_type()
        if filename or part.get_content_maintype() != "text":
            atts.append(f"{decode_mime_header(filename or '')}:{hashlib.sha256(payload).hexdigest()}")
            continue
        text = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
        (plain if ctype == "text/plain" else htmls).append(text)
    body = "".join(plain) if plain else html.unescape(re.sub(r"<[^>]+>", "", "".join(htmls)))
    body = re.sub(r"\s+", "", body)
    data = json.dumps([subject, rcpts, body, sorted(atts)], ensure_ascii=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()[:32]


def recent_pang_sent_at(acc_id, fp, now):
    """PANG_DUP_SECONDS 안에 같은 지문으로 보낸 시각(없으면 None)."""
    for item in processed_ids.get(f"{acc_id}:pang_recent", []):
        ts, _, old = item.partition("|")
        try:
            if old == fp and now - float(ts) < PANG_DUP_SECONDS:
                return float(ts)
        except ValueError:
            continue
    return None


def process_pang(conn, config):
    """표시 주소가 숨은참조에 든 Gmail 초안을 찾아, 같은 버전이 wait_seconds 동안 그대로면 SMTP로 보낸다."""
    acc_id, service, pang = conn["acc_id"], conn["service"], config["pang"]
    record_key = f"{acc_id}:pang"   # 발송 완료한 초안 버전(Gmail message id) — 초안 삭제 실패 시 중복 발송 방지
    failed_key = f"{acc_id}:pang_failed"   # 실패(알림 보냄)한 초안 버전 — 같은 버전은 자동 재시도 안 함
    wait = float(pang.get("wait_seconds", 10))
    now = time.time()

    resp = service.users().drafts().list(userId="me", q=f"bcc:{PANG_BCC}", maxResults=20).execute()
    drafts = resp.get("drafts", [])
    live = set()
    sent_count = 0
    for d in drafts:
        draft_id, gmail_id = d["id"], d["message"]["id"]
        key = (acc_id, draft_id)
        live.add(key)

        if gmail_id in processed_ids.get(record_key, []):
            # 이미 보냈는데 초안 삭제만 실패한 경우 → 삭제만 다시 시도
            try:
                service.users().drafts().delete(userId="me", id=draft_id).execute()
                logger.info(f"[{acc_id}] - 메일팡: 발송 완료된 초안 삭제(재시도) draft={draft_id}")
            except Exception as e:
                logger.warning(f"[{acc_id}] - 메일팡: 발송 완료된 초안 삭제 실패 draft={draft_id}: {e}")
            continue
        if gmail_id in processed_ids.get(failed_key, []):
            continue   # 같은 버전은 알림 후 재시도하지 않음. Pang을 다시 누르면(저장 → 새 버전) 다시 시도.

        # 변경 대기: 같은 버전(message id)을 처음 본 뒤 wait_seconds 동안 그대로여야 보낸다(아직 편집 중일 수 있음).
        prev = pang_seen.get(key)
        if not prev or prev[0] != gmail_id:
            prev = (gmail_id, now)
            pang_seen[key] = prev
        if now - prev[1] < wait:
            continue

        if sent_count >= PANG_MAX_PER_CHECK:
            break
        sent_count += 1
        send_one_pang(conn, config, draft_id, gmail_id, record_key, prev[1])

    for key in [k for k in pang_seen if k[0] == acc_id and k not in live]:
        del pang_seen[key]


def send_one_pang(conn, config, draft_id, gmail_id, record_key, seen_at=0):
    acc_id, service, pang = conn["acc_id"], conn["service"], config["pang"]
    subject, to_text = "(제목 확인 전)", ""
    stage = "초안 읽기"
    try:
        draft = service.users().drafts().get(userId="me", id=draft_id, format="raw").execute()
        if draft["message"]["id"] != gmail_id:
            return   # 그 사이 다시 저장됨 → 다음 검사에서 새 버전으로 대기부터
        raw = base64.urlsafe_b64decode(draft["message"]["raw"])

        stage = "메일 만들기"
        built = build_pang_messages(raw, pang)
        if built is None:
            logger.info(f"[{acc_id}] - 메일팡: 숨은참조에 표시 주소가 없어 건너뜀 draft={draft_id}")
            remember_processed_id(f"{acc_id}:pang_failed", gmail_id)
            return
        send_bytes, copy_bytes, recipients, info = built
        subject, to_text = info["subject"], info["to"]
        if not recipients:
            raise ValueError("받는 사람이 없습니다(받는사람·참조·숨은참조 모두 비어 있음).")

        stage = "중복 확인"
        fp = pang_fingerprint(raw)
        dup_at = recent_pang_sent_at(acc_id, fp, time.time())
        if dup_at is not None:
            handle_pang_duplicate(conn, draft_id, gmail_id, record_key, subject, to_text, dup_at)
            return

        stage = "SMTP 발송"
        t0 = time.time()
        refused, route = pang_smtp_send(pang, config["imap"], info["from_addr"], recipients, send_bytes)
        remember_processed_id(record_key, gmail_id)   # 발송 성공 즉시 기록(이후 단계 실패 시 중복 발송 방지)
        remember_processed_id(f"{acc_id}:pang_recent", f"{int(time.time())}|{fp}")
        logger.info(f"[{acc_id}] - 메일팡 발송 성공: {subject[:40]} → {to_text} (Message-ID: {info['message_id']}, 경로: {route}, "
                    f"SMTP {time.time() - t0:.1f}초, 발견→발송 {time.time() - seen_at:.1f}초)")
    except Exception as e:
        remember_processed_id(f"{acc_id}:pang_failed", gmail_id)
        logger.error(f"[{acc_id}] - 메일팡 실패({stage}): {subject[:40]} → {to_text}: {e}")
        report_pang_error(conn, subject, to_text, f"{stage} 실패: {e}\n초안은 임시보관함에 그대로 있습니다. 확인 후 Pang을 다시 누르면 재시도합니다.")
        return

    problems = []
    if refused:
        problems.append("일부 받는 사람 거부: " + ", ".join(f"{a} ({c} {m.decode(errors='replace') if isinstance(m, bytes) else m})"
                                                       for a, (c, m) in refused.items()))

    # 보낸메일함 사본 저장(IMAP). 보낸메일 동기화가 켜져 있으면 이 사본이 Gmail 보낸편지함으로 옮겨진다.
    sent_folder = conn.get("pang_sent_folder")
    if sent_folder:
        try:
            st, data = conn["server"].append(f'"{sent_folder}"', "(\\Seen)",
                                             imaplib.Time2Internaldate(time.time()), copy_bytes)
            if st != "OK":
                raise RuntimeError(f"{st} {data}")
            logger.info(f"[{acc_id}] - 메일팡: 보낸메일함 사본 저장 완료")
        except Exception as e:
            problems.append(f"보낸메일함 사본 저장 실패: {e}")
    else:
        problems.append("보낸메일함(\\Sent)을 찾지 못해 사본을 저장하지 못했습니다.")

    try:
        service.users().drafts().delete(userId="me", id=draft_id).execute()
    except Exception as e:
        problems.append(f"초안 삭제 실패(다음 검사에서 다시 삭제 시도, 재발송은 안 함): {e}")

    if problems:
        logger.warning(f"[{acc_id}] - 메일팡 후처리 문제: {' / '.join(problems)}")
        report_pang_error(conn, subject, to_text, "메일은 발송됐습니다. 다만: " + " / ".join(problems))


def handle_pang_duplicate(conn, draft_id, gmail_id, record_key, subject, to_text, dup_at):
    """최근에 같은 내용을 보낸 초안 → 보내지 않고 초안을 지운 뒤 알린다."""
    acc_id, service = conn["acc_id"], conn["service"]
    sent_time = datetime.fromtimestamp(dup_at).strftime("%H:%M:%S")
    remember_processed_id(record_key, gmail_id)   # 초안 삭제가 실패해도 다음 검사에서 삭제만 재시도(발송 안 함)
    logger.warning(f"[{acc_id}] - 메일팡 중복 차단: {subject[:40]} → {to_text} ({sent_time}에 같은 내용 발송함, "
                   f"{PANG_DUP_SECONDS // 60}분 안) draft={draft_id}")
    note = ""
    try:
        service.users().drafts().delete(userId="me", id=draft_id).execute()
    except Exception as e:
        note = f" 초안 삭제는 실패했습니다(다음 검사에서 다시 시도): {e}"
    report_pang_error(conn, subject, to_text,
                      f"{sent_time}에 같은 내용(제목·받는 사람·본문·첨부)을 이미 보냈기 때문에 이번 초안은 보내지 않고 지웠습니다."
                      f"{note}\n보낸편지함을 확인하고, 이미 발송된 메일이 임시보관함에 보이면, 클릭하지 말고 새로고침(F5)하세요. "
                      f"같은 메일을 정말 다시 보내려면 {PANG_DUP_SECONDS // 60}분 뒤에 보내거나 내용을 조금 바꾸고, Pang을 누르세요.",
                      title_prefix="[MailPang 중복 차단]", heading="⚠️ MailPang 중복 발송 차단")


def report_pang_error(conn, subject, to_text, reason, title_prefix="[MailPang Error]", heading="⚠️ MailPang 발송 에러 리포트"):
    try:
        send_error_report(conn["service"], conn["my_email"], None, subject, to_text, reason,
                          conn["acc_id"], None, title_prefix=title_prefix,
                          heading=heading, sender_label="받는 사람")
    except Exception as e:
        logger.error(f"[{conn['acc_id']}]   [!] 메일팡 에러 리포트 발송 실패: {e}")


def connect_account(config, pang_problems, pang_problems_reported):
    """계정 하나의 IMAP/Gmail 연결을 만든다. 실패하면 프로그램을 종료한다(cron이 다시 띄움)."""
    acc_id = config["id"]
    token_file = config["gmail"]["token_file"]
    
    if not os.path.exists(token_file):
        logger.info(f"[{acc_id}] 인증 토큰({token_file})이 없습니다. 인증 절차를 시작합니다.")
        get_gmail_service(token_file)
        logger.info(f"[{acc_id}] 새 인증 토큰이 생성되었습니다.")
        
    logger.info(f"[{acc_id}] IMAP/Gmail 서버 연결 중...")
    try:
        server = imaplib.IMAP4_SSL(config["imap"]["host"])
        server.login(config["imap"]["user"], config["imap"]["pass"])
        trash_folder = get_trash_folder(server)
        error_action, error_folder, sent = setup_folders(server, config, acc_id)
        # 메일팡: 발송 사본을 저장할 원본 서버 보낸메일함
        pang_ok = "pang" in config and acc_id not in pang_problems
        pang_sent_folder = get_sent_folder(list_folders(server)) if pang_ok else None
        if pang_ok and not pang_sent_folder:
            logger.error(f"[{acc_id}] 메일팡: 보낸메일함(\\Sent)을 찾지 못해 발송 사본은 저장되지 않습니다.")
        server.select("INBOX")
        
        service = get_gmail_service(token_file)
        profile = service.users().getProfile(userId='me').execute()
        my_email = profile.get('emailAddress')

        if acc_id in pang_problems and acc_id not in pang_problems_reported:
            pang_problems_reported.add(acc_id)
            try:
                send_error_report(service, my_email, None, "메일팡 설정 오류", "config.py",
                                  "\n".join(pang_problems[acc_id]) + "\n이 계정의 메일팡 발송은 꺼져 있습니다(받은메일 이관은 계속). "
                                  f"config.py를 고친 뒤 재시작하세요(늦어도 다음 날 {DAILY_RESTART_HOUR}시 이후 정기 재시작 때 반영).", acc_id, None,
                                  title_prefix="[MailPang Error]", heading="⚠️ MailPang 설정 오류", sender_label="파일")
            except Exception as e:
                logger.error(f"[{acc_id}]   [!] 메일팡 설정 오류 알림 발송 실패: {e}")

        conn = {
            "acc_id": acc_id,
            "server": server,
            "service": service,
            "trash_folder": trash_folder,
            "my_email": my_email,
            # 계정별 웹메일 바로가기 URL(비즈메카 외에는 None -> 버튼 생략)
            "webmail_url": get_webmail_url(config["imap"]["host"]),
            "polling_time": config.get("polling_time", 10),
            "success_action": config.get("success_action", "휴지통이동"),
            "error_action": error_action,
            "error_folder": error_folder,   # error_action이 메일함 이름일 때
            "sent": sent,                   # 보낸메일 동기화 설정. None이면 꺼짐
            "config": config,
            "pang_sent_folder": pang_sent_folder,   # 메일팡 발송 사본 저장 메일함
            "pang_ok": pang_ok,                     # 메일팡 설정이 있고 검사 통과

            "session_start": time.time(),
            "next_check": time.time() # 시작하자마자 첫 검사를 위해 현재 시간 기록
        }
        logger.info(f"[{acc_id}] 연결 완료(세션 유지 {session_state['accounts'][acc_id]['minutes']}분).")
        return conn
    except Exception as e:
        logger.error(f"[{acc_id}] 초기 연결 실패: {e}")
        os._exit(1)


def close_connection(conn):
    try:
        conn["server"].close()
        conn["server"].logout()
    except Exception:
        pass


def main():
    global processed_ids, session_state
    processed_ids = load_processed_ids()
    session_state = load_session_state()
    logger.info(f"메일팡 데몬 v{MAILPANG_DAEMON_VERSION} 시작(순차/Polling 모드).")
    if not run_once:
        if is_daily_due():
            judge_sessions()
        save_session_state()

    # 메일팡 설정을 미리 검사. 틀린 계정은 메일팡만 끄고(받은메일 이관은 계속) 로그 + 알림 메일 1회(실행마다).
    pang_problems = {}
    for config in ACCOUNTS_CONFIG:
        if "pang" in config:
            problems = check_pang_config(config["pang"])
            if problems:
                pang_problems[config["id"]] = problems
                for msg in problems:
                    logger.error(f"[{config['id']}] 메일팡 설정 오류: {msg}")
                logger.error(f"[{config['id']}] 메일팡 설정 오류로 이 계정의 메일팡 발송은 꺼집니다(받은메일 이관은 계속). config.py를 고친 뒤 재시작하세요(늦어도 다음 날 {DAILY_RESTART_HOUR}시 이후 정기 재시작 때 반영).")
    pang_problems_reported = set()
    
    # 1. 순차적으로 모든 계정 연결 수립
    connections = [connect_account(config, pang_problems, pang_problems_reported) for config in ACCOUNTS_CONFIG]

    # 2. 순차 반복 처리 루프
    while True:
        # 하루 1번 정기 재시작: DAILY_RESTART_HOUR시가 지났는데 오늘 판정을 안 했으면 종료하고 cron이 1분 안에 다시 띄운다.
        # 세션 판정은 다시 뜬 직후(main 시작)에 한다. 판정 시각을 파일에 저장하므로 같은 날 또 종료하지 않는다.
        # (오래 도는 프로세스의 메모리·연결 상태를 매일 새로 시작하는 안전장치)
        if not run_once and is_daily_due():
            logger.info(f"{DAILY_RESTART_HOUR}시 정기 재시작을 위해 프로그램을 종료합니다.")
            break

        # 세션 유지 시간이 지난 계정만 끊고 재접속
        for i, conn in enumerate(connections):
            minutes = session_state["accounts"][conn["acc_id"]]["minutes"]
            if not run_once and time.time() - conn["session_start"] >= minutes * 60:
                logger.info(f"[{conn['acc_id']}] 세션 유지 시간({minutes}분) 경과. 재접속합니다.")
                close_connection(conn)
                connections[i] = connect_account(conn["config"], pang_problems, pang_problems_reported)

        current_time = time.time()
        for conn in connections:
            # 해당 계정의 검사 주기가 돌아왔는지 확인
            if current_time >= conn["next_check"]:
                try:
                    process_unread(
                        conn["server"], 
                        conn["service"], 
                        conn["acc_id"], 
                        conn["my_email"], 
                        conn["trash_folder"],
                        conn["success_action"],
                        conn["error_action"],
                        conn["webmail_url"],
                        conn["error_folder"]
                    )
                    if conn["sent"]:
                        process_sent(
                            conn["server"],
                            conn["service"],
                            conn["acc_id"],
                            conn["my_email"],
                            conn["sent"],
                            conn["webmail_url"]
                        )
                except Exception as e:
                    logger.error(f"[{conn['acc_id']}] 처리 중 치명적 오류 발생: {e}")
                    if not run_once:
                        shorten_session_if_cut(conn)
                    os._exit(1)

                # 메일팡 발송. 여기서 난 오류는 받은메일 이관을 멈추지 않도록 로그만 남긴다.
                if conn["pang_ok"]:
                    try:
                        process_pang(conn, conn["config"])
                    except Exception as e:
                        logger.error(f"[{conn['acc_id']}] 메일팡 처리 중 오류: {e}")
                
                # 처리 완료 후, 현재 시간 기준으로 다음 검사 시간 갱신
                conn["next_check"] = time.time() + conn["polling_time"]
                
        if run_once:
            logger.info("run_once 모드: 전체 계정 처리가 완료되어 프로그램을 종료합니다.")
            break
            
        # 모든 계정 중 가장 먼저 돌아오는 다음 검사 시간까지 대기
        sleep_time = min(c["next_check"] for c in connections) - time.time()
        if sleep_time > 0:
            time.sleep(sleep_time)
        else:
            time.sleep(1) # 시간 계산 오차 방지용 최소 대기
        
    # 3. 종료 시 연결 해제
    for conn in connections:
        close_connection(conn)

    logger.info("프로그램 종료.")

if __name__ == "__main__":
    main()
