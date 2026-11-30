import socket
import sys
import uuid


def check_health(host: str = "127.0.0.1", port: int = 5062, timeout: float = 2.0) -> bool:
    call_id = f"health-{uuid.uuid4().hex[:8]}"
    options_msg = (
        f"OPTIONS sip:{host}:{port} SIP/2.0\r\n"
        f"Via: SIP/2.0/UDP {host}:50999;branch=z9hG4bK-{uuid.uuid4().hex[:8]}\r\n"
        f"Max-Forwards: 70\r\n"
        f"To: <sip:{host}:{port}>\r\n"
        f"From: <sip:healthcheck@{host}>;tag={uuid.uuid4().hex[:8]}\r\n"
        f"Call-ID: {call_id}\r\n"
        f"CSeq: 1 OPTIONS\r\n"
        f"Contact: <sip:healthcheck@{host}>\r\n"
        f"Accept: application/sdp\r\n"
        f"Content-Length: 0\r\n\r\n"
    )

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(timeout)
    try:
        sock.sendto(options_msg.encode("utf-8"), (host, port))
        data, _ = sock.recvfrom(2048)
        response_text = data.decode("utf-8", errors="replace")
        if "SIP/2.0 200 OK" in response_text:
            print("OK: Voice Gateway responded to SIP OPTIONS with 200 OK")
            return True
        else:
            print(f"WARN: Unexpected response from gateway: {response_text[:100]}")
            return False
    except socket.timeout:
        print("ERROR: Healthcheck timed out waiting for SIP OPTIONS response")
        return False
    except Exception as e:
        print(f"ERROR: Healthcheck failed: {e}")
        return False
    finally:
        sock.close()


def main() -> None:
    host = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 5062
    success = check_health(host=host, port=port)
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
