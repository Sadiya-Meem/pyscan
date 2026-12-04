# demo_lab.py
# Starts a few fake "services" on this machine so PyScan has something to find.
# They only listen on 127.0.0.1 (this computer), so nothing is exposed.
#
#   python3 demo_lab.py start   -> start the fake services
#   python3 demo_lab.py stop    -> stop them again
#
# OS concept: each fake service runs as its own background PROCESS,
# so PyScan's "Process" column shows a different PID for each one.

import os
import signal
import socket
import subprocess
import sys

# port: (service name, greeting the fake service sends, like a real version banner)
DEMO_SERVICES = {
    2323:  ("Telnet (alternate)", "Ubuntu 18.04 LTS telnetd - login:"),
    3306:  ("MySQL", "5.7.44 MySQL Community Server (demo)"),
    5900:  ("VNC", "RFB 003.008"),
    6379:  ("Redis", "redis_version:6.0.9 (no password set)"),
    8080:  ("HTTP (alternate)", "Apache Tomcat/9.0.30 (demo)"),
    27017: ("MongoDB", "MongoDB 4.4.6 (authentication disabled)"),
}
PID_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".demo_pids")


def serve(port):
    """Run one fake service: accept connections and send its greeting line."""
    banner = DEMO_SERVICES[port][1]
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", port))
    srv.listen()
    while True:
        conn, _ = srv.accept()
        try:
            conn.sendall(f"{banner}\r\n".encode())
        except OSError:
            pass
        conn.close()


def start():
    stop(quiet=True)
    pids = []
    for port, (name, _) in DEMO_SERVICES.items():
        p = subprocess.Popen([sys.executable, __file__, "serve", str(port)],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        pids.append(str(p.pid))
        print(f"  started {name:<20} on port {port:<6} (PID {p.pid})")
    with open(PID_FILE, "w") as f:
        f.write("\n".join(pids))
    print("Demo lab is running. Stop it with: python3 demo_lab.py stop")


def stop(quiet=False):
    if not os.path.exists(PID_FILE):
        if not quiet:
            print("Demo lab is not running.")
        return
    for pid in open(PID_FILE).read().split():
        try:
            os.kill(int(pid), signal.SIGTERM)
        except (ProcessLookupError, ValueError):
            pass
    os.remove(PID_FILE)
    if not quiet:
        print("Demo lab stopped.")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "start":
        start()
    elif cmd == "stop":
        stop()
    elif cmd == "serve":
        serve(int(sys.argv[2]))
    else:
        print("Usage: python3 demo_lab.py start | stop")
