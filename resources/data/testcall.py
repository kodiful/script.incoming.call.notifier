# sip_incoming.py

'''
たとえば、Raspberry Pi 上で着信側の pjsua2 アプリが UDP 5060 を待ち受け、SIP ユーザー名が 100 なら、
同じ Pi 上で次のように実行します。別の端末から送る場合は 127.0.0.1 を Pi の IP アドレスに置き換えます。

python3 testcall.py 127.0.0.1 --port 5060 --caller 0457887878 --called 5

この例の範囲は 最初の INVITE の送信と応答の確認です。`pjsua2` の onIncomingCall() が発火するか、
発信者番号を取り出せるかを試せます。応答後の ACK、呼び出しを止める CANCEL、通話を終了する BYE、RTP 音声まで試す場合は、
送信側にも pjsua2 を使うと SIP の状態管理を任せられます。
'''

import argparse
import socket
import uuid

parser = argparse.ArgumentParser(description="SIPの外線着信を模擬する")
parser.add_argument("host", help="着信側のIPアドレスまたはホスト名")
parser.add_argument("--port", type=int, default=5060, help="着信側のUDPポート")
parser.add_argument("--caller", default="0312345678", help="発信者番号")
parser.add_argument("--called", default="100", help="着信先番号またはSIPユーザー名")
args = parser.parse_args()

with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sip:
    sip.connect((args.host, args.port))
    local_ip, sip_port = sip.getsockname()
    remote_ip, remote_port = sip.getpeername()
    target = f"sip:{args.called}@{remote_ip}:{remote_port}"
    token = uuid.uuid4().hex

    # SDPで通知するRTPポートを確保する
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as rtp:
        rtp.bind((local_ip, 0))
        rtp_port = rtp.getsockname()[1]

        sdp = "\r\n".join([
            "v=0",
            f"o=- 1 1 IN IP4 {local_ip}",
            "s=SIP test call",
            f"c=IN IP4 {local_ip}",
            "t=0 0",
            f"m=audio {rtp_port} RTP/AVP 0 8",
            "a=rtpmap:0 PCMU/8000",
            "a=rtpmap:8 PCMA/8000",
            "",
        ]).encode("ascii")

        headers = "\r\n".join([
            f"INVITE {target} SIP/2.0",
            f"Via: SIP/2.0/UDP {local_ip}:{sip_port};branch=z9hG4bK{token};rport",
            "Max-Forwards: 70",
            f"From: <sip:{args.caller}@{local_ip}>;tag={token[:12]}",
            f"To: <{target}>",
            f"Call-ID: {token}@{local_ip}",
            "CSeq: 1 INVITE",
            f"Contact: <sip:{args.caller}@{local_ip}:{sip_port}>",
            "Content-Type: application/sdp",
            f"Content-Length: {len(sdp)}",
            "",
            "",
        ]).encode("ascii")

        sip.send(headers + sdp)
        print(f"INVITE sent: {args.caller} -> {target}")

        sip.settimeout(3)
        while True:
            try:
                response = sip.recv(65535)
            except socket.timeout:
                print("3秒間、追加のSIP応答がありませんでした")
                break

            status_line = response.split(b"\r\n", 1)[0].decode(errors="replace")
            print(status_line)

            parts = status_line.split()
            if len(parts) >= 2 and parts[0] == "SIP/2.0" and parts[1].isdigit():
                if int(parts[1]) >= 200:
                    break