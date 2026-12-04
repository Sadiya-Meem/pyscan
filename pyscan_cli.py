# pyscan_cli.py
# Command-line version of PyScan, for the Linux terminal (like nmap).
#   python3 pyscan_cli.py 127.0.0.1               -> quick scan (common ports)
#   python3 pyscan_cli.py 127.0.0.1 -p 1-1024     -> a port range
#   python3 pyscan_cli.py 127.0.0.1 -p full -t 300

import argparse
import sys
import time
from scanner import validate_input, scan_range, grab_banners, host_is_up
from services import COMMON_PORTS, get_service, get_risk, security_score
from linux_info import get_listening_processes, is_local
from vulns import check_banner

COLOUR = {"High": "\033[91m", "Medium": "\033[93m", "Low": "\033[92m"}
RESET = "\033[0m"


def parse_ports(text):
    """Turn 'quick', 'full' or '20-80' into (list of ports, start, end)."""
    if text == "quick":
        return sorted(COMMON_PORTS), 1, 1
    if text == "full":
        return list(range(1, 65536)), 1, 65535
    start, _, end = text.partition("-")
    start, end = int(start), int(end or start)
    return list(range(start, end + 1)), start, end


def main():
    ap = argparse.ArgumentParser(description="PyScan: Linux network security auditor")
    ap.add_argument("target", help="IP address to scan, e.g. 127.0.0.1")
    ap.add_argument("-p", "--ports", default="quick", help="quick, full, or a range like 1-1024")
    ap.add_argument("-t", "--threads", type=int, default=200, help="threads (default 200)")
    args = ap.parse_args()

    try:
        ports, start, end = parse_ports(args.ports)
    except ValueError:
        sys.exit("Ports must be quick, full, or a range like 1-1024")
    error = validate_input(args.target, start, end)
    if error:
        sys.exit(error)

    print(f"PyScan: scanning {len(ports):,} ports on {args.target} with {args.threads} threads...")
    t0 = time.time()
    open_ports = scan_range(args.target, ports, threads=args.threads)
    took = time.time() - t0

    if not open_ports and not host_is_up(args.target):
        print("No answer at all: the host may be off, or a firewall blocks everything.")
        return

    banners = grab_banners(args.target, open_ports)
    local = is_local(args.target)
    procs = get_listening_processes() if local else {}

    print(f"\n{'PORT':<7}{'SERVICE':<20}{'RISK':<8}{'PROCESS':<24}VERSION")
    for p in open_ports:
        risk = get_risk(p)[0]
        info = procs.get(p, {})
        proc = f"{info['process']} ({info['pid']})" if info.get("pid") else (
            "-" if local else "remote host")
        print(f"{p:<7}{get_service(p)[:19]:<20}{COLOUR[risk]}{risk:<8}{RESET}"
              f"{proc[:23]:<24}{banners.get(p, '')[:45]}")
        for sev, msg in check_banner(banners.get(p, "")):
            print(f"{'':7}! [{sev}] {msg}")

    score, grade = security_score([get_risk(p)[0] for p in open_ports])
    print(f"\n{len(open_ports)} open port(s) · {took:.1f} s · "
          f"security score {score}/100, grade {grade}")


if __name__ == "__main__":
    main()
