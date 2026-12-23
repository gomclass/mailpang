# 메일팡 SMTP 시험: config.py의 pang 설정으로 시험 메일 1통을 실제로 보낸다.
# 데몬과 같은 발송 코드를 쓰므로 터널 설정(pang.tunnel)도 그대로 따른다.
# 접속만 보는 확인과 달리, 내 리눅스 서버 IP 차단(SBL·RBL 등)이 보낼 때 드러나는 경우까지 잡는다.
#
# 사용(MailPangDaemon 폴더에서): python3 smtp_test.py <계정 id> [받는 주소]
#   받는 주소를 생략하면 pang.from 주소(자기 자신)로 보낸다.
# 비밀번호는 출력하지 않는다.
import sys

USAGE = "사용: python3 smtp_test.py <계정 id> [받는 주소]"
if len(sys.argv) < 2:
    # 인자 없이 데몬을 불러오면 로그가 파일로 가므로, 먼저 멈춘다.
    print(USAGE)
    sys.exit(2)

from email.message import EmailMessage
from email.utils import formatdate, make_msgid, parseaddr

import MailPangDaemon as daemon   # 인자가 있으면 데몬 로그는 화면으로만 나온다

acc_id = sys.argv[1]
acc = next((a for a in daemon.ACCOUNTS_CONFIG if a.get("id") == acc_id), None)
if acc is None:
    ids = ", ".join(str(a.get("id")) for a in daemon.ACCOUNTS_CONFIG)
    print(f"계정 id '{acc_id}'가 config.py에 없습니다. 있는 id: {ids}")
    sys.exit(1)
pang = acc.get("pang")
if not pang:
    print(f"'{acc_id}' 계정에 pang 설정이 없습니다.")
    sys.exit(1)
problems = daemon.check_pang_config(pang)
if problems:
    print("메일팡 설정 오류:")
    for p in problems:
        print(" -", p)
    sys.exit(1)

from_addr = parseaddr(pang["from"])[1]
to_addr = sys.argv[2] if len(sys.argv) > 2 else from_addr

msg = EmailMessage()
msg["From"] = pang["from"]
msg["To"] = to_addr
msg["Subject"] = "[MailPang] SMTP 시험 메일"
msg["Date"] = formatdate(localtime=True)
msg["Message-ID"] = make_msgid(domain=from_addr.rsplit("@", 1)[-1])
msg.set_content("메일팡 데몬 설치 확인용 시험 메일입니다. 이 메일이 왔다면 SMTP 발송이 됩니다.\n")

print(f"시험 메일 발송: {acc_id} → {to_addr} (SMTP {pang['smtp']['host']}, 터널 {'사용' if daemon.pang_tunnel_config(pang) else '안 씀'})")
try:
    refused, route = daemon.pang_smtp_send(pang, acc["imap"], from_addr, [to_addr], msg.as_bytes())
except Exception as e:
    print(f"실패: {e}")
    text = str(e)
    if any(k in text for k in ("Listed by", "SBL", "XBL", "RBL", "blacklist", "blocked", "553", "554", "550 5.7")):
        if daemon.pang_tunnel_config(pang):
            print("→ 메일팡 터널(Cloudflare)의 IP가 차단된 것으로 보입니다. INSTALL.md ⑥대로 서버의 임시 공용 IP를 바꾸고 config의 tunnel 줄을 지우세요.")
        else:
            print("→ 내 리눅스 서버 IP가 차단된 것으로 보입니다. INSTALL.md ⑥대로 서버의 임시 공용 IP를 바꾸세요.")
    elif "auth" in text.lower() or "535" in text:
        print("→ 로그인 실패입니다. 아이디·비밀번호(앱 비밀번호)와 메일 서비스의 SMTP 사용 설정을 확인하세요.")
    else:
        print("→ SMTP 주소·security(ssl/starttls)를 확인하세요. 접속 자체가 안 되면 내 리눅스 서버 IP 차단일 수 있습니다(INSTALL.md ⑥).")
    sys.exit(1)
if refused:
    print(f"실패: 받는 주소 거부 {refused}")
    sys.exit(1)
print(f"성공(경로: {route}). {to_addr} 받은편지함에 '[MailPang] SMTP 시험 메일'이 왔는지 확인하세요.")
