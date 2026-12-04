# scanner.py
# Backend: finds open TCP ports, reads service banners, and discovers hosts.
#
# OS concept: each network check spends most of its time waiting, so instead
# of doing them one by one, we hand them to a pool of worker THREADS. The
# operating system runs these threads concurrently, so the work is much faster.

import errno
import ipaddress
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed


def validate_input(ip, start, end):
    """Return an error message if the input is wrong, or None if it is fine."""
    try:
        ipaddress.ip_address(ip)
    except ValueError:
        return f"'{ip}' is not a valid IP address."
    if not (1 <= start <= 65535 and 1 <= end <= 65535):
        return "Ports must be between 1 and 65535."
    if start > end:
        return "Start port must be smaller than or equal to end port."
    return None


def _connect(ip, port, timeout):
    """Try one TCP connection and return the error code (0 = open)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        return s.connect_ex((ip, port))
    except OSError as e:
        return e.errno or -1
    finally:
        s.close()


def scan_port(ip, port, timeout=0.5):
    """Return True if the port is open."""
    return _connect(ip, port, timeout) == 0


class ScanTracker:
    """Records what every worker thread does during a scan.

    OS concept: each Python thread here is a real Linux thread with its own
    thread ID (TID). We note which thread checked which port and when, so the
    dashboard can show the order in which the threads ran.
    """

    def __init__(self):
        self.lock = threading.Lock()   # threads share these lists, so only one may write at a time
        self.t0 = time.perf_counter()
        self.events = []               # one entry for every port check
        self.live = {}                 # thread name -> what that thread is doing now

    def _now(self):
        """Milliseconds since the scan started."""
        return (time.perf_counter() - self.t0) * 1000

    def begin(self, port):
        name = threading.current_thread().name
        with self.lock:
            info = self.live.setdefault(name, {"tid": threading.get_native_id(), "port": None,
                                                "status": "", "done": 0, "open": 0})
            info["port"], info["status"] = port, "running"
        return self._now()

    def end(self, port, start, is_open):
        name = threading.current_thread().name
        with self.lock:
            info = self.live[name]
            info["done"] += 1
            info["open"] += int(is_open)
            info["status"] = "waiting"
            self.events.append({"thread": name, "tid": info["tid"], "port": port,
                                "start_ms": start, "end_ms": self._now(), "open": is_open})

    def finish_all(self):
        with self.lock:
            for info in self.live.values():
                info["status"] = "finished"

    def snapshot(self):
        """A safe copy of what every thread is doing right now."""
        with self.lock:
            return {name: dict(info) for name, info in self.live.items()}


def scan_range(ip, ports, threads=100, progress=None, tracker=None):
    """Scan many ports in parallel and return the open ones (sorted).

    threads:  how many ports are checked at the same time
    progress: optional function called with a number between 0 and 1
    tracker:  optional ScanTracker that records what each thread does
    """
    open_ports = []
    total = len(ports)
    done = 0
    last_update = 0.0

    def job(port):
        if tracker is None:
            return scan_port(ip, port)
        start = tracker.begin(port)
        result = scan_port(ip, port)
        tracker.end(port, start, result)
        return result

    with ThreadPoolExecutor(max_workers=threads, thread_name_prefix="worker") as pool:
        jobs = {pool.submit(job, p): p for p in ports}
        for fut in as_completed(jobs):
            if fut.result():
                open_ports.append(jobs[fut])
            done += 1
            now = time.perf_counter()
            if progress and (now - last_update > 0.3 or done == total):
                last_update = now
                progress(done / total)
    if tracker:
        tracker.finish_all()
    return sorted(open_ports)


# ---------------- Service version detection (banner grabbing) ----------------

def grab_banner(ip, port, timeout=1.5):
    """Connect to an open port and read what the service says about itself.

    Many services (SSH, FTP, mail, databases) send a greeting line first.
    Web servers stay quiet until asked, so we send a tiny HTTP request and
    read the 'Server:' header from the answer.
    """
    try:
        s = socket.create_connection((ip, port), timeout=timeout)
    except OSError:
        return ""
    try:
        try:
            data = s.recv(1024)
        except socket.timeout:
            data = b""
        if not data:
            s.sendall(b"HEAD / HTTP/1.0\r\nHost: " + ip.encode() + b"\r\n\r\n")
            try:
                data = s.recv(2048)
            except socket.timeout:
                data = b""
    except OSError:
        data = b""
    finally:
        s.close()

    text = data.decode(errors="ignore")
    for line in text.splitlines():
        if line.lower().startswith("server:"):
            return line.split(":", 1)[1].strip()[:60]
    first = text.strip().splitlines()[0] if text.strip() else ""
    return "".join(ch for ch in first if ch.isprintable())[:60]


def grab_banners(ip, ports, threads=20):
    """Banner-grab several open ports in parallel. Returns {port: banner}."""
    if not ports:
        return {}
    with ThreadPoolExecutor(max_workers=threads) as pool:
        return dict(zip(ports, pool.map(lambda p: grab_banner(ip, p), ports)))


# ---------------- Network discovery ----------------

PROBE_PORTS = (22, 80, 443, 445, 135, 139, 3389, 8080, 21, 53)
ALIVE_CODES = {0, errno.ECONNREFUSED}  # open, or "refused" = host answered


def host_is_up(ip, timeout=0.4):
    """A host is up if any probe port is open or actively refuses us."""
    for port in PROBE_PORTS:
        if _connect(ip, port, timeout) in ALIVE_CODES:
            return True
    return False


def discover_hosts(network, threads=128, progress=None):
    """Find live hosts in a network such as 10.0.2.0/24. Returns a list of IPs."""
    hosts = [str(h) for h in ipaddress.ip_network(network, strict=False).hosts()]
    alive, done = [], 0
    with ThreadPoolExecutor(max_workers=threads) as pool:
        jobs = {pool.submit(host_is_up, h): h for h in hosts}
        for job in as_completed(jobs):
            if job.result():
                alive.append(jobs[job])
            done += 1
            if progress:
                progress(done / len(hosts))
    return sorted(alive, key=ipaddress.ip_address)


def my_network():
    """Guess this machine's own IP and its /24 network (e.g. 10.0.2.0/24)."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        my_ip = s.getsockname()[0]
        s.close()
    except OSError:
        my_ip = "127.0.0.1"
    return my_ip, str(ipaddress.ip_network(my_ip + "/24", strict=False))
