# linux_info.py
# Reads information straight from the Linux kernel through the /proc filesystem.
#
# OS concepts used here:
#   /proc/net/tcp, /proc/net/tcp6  -> table of all TCP sockets the kernel knows
#   /proc/<PID>/fd                 -> open file descriptors of each process
#   /proc/<PID>/comm, cmdline      -> name and command of each process
# In Linux "everything is a file": a network socket appears as socket:[inode]
# inside a process's fd folder, so we can match a port to its process.

import os
import platform
import pwd

LISTEN = "0A"  # kernel code for the LISTEN state


def _listening_sockets():
    """Return {inode: port} for every TCP socket in LISTEN state."""
    sockets = {}
    for path in ("/proc/net/tcp", "/proc/net/tcp6"):
        try:
            with open(path) as f:
                next(f)  # skip the header line
                for line in f:
                    parts = line.split()
                    local_addr, state, inode = parts[1], parts[3], parts[9]
                    if state == LISTEN:
                        port = int(local_addr.split(":")[1], 16)  # port is in hex
                        sockets[inode] = port
        except FileNotFoundError:
            pass
    return sockets


def _read(path):
    try:
        with open(path, "rb") as f:
            return f.read().replace(b"\0", b" ").decode(errors="ignore").strip()
    except OSError:
        return ""


def _short_command(cmd):
    """Make a command line shorter by removing long folder paths."""
    words = [os.path.basename(w) if "/" in w else w for w in cmd.split()]
    return " ".join(words)[:60]


def get_listening_processes():
    """Return {port: {"process", "pid", "user", "command"}} for this machine."""
    sockets = _listening_sockets()
    result = {}
    for pid in filter(str.isdigit, os.listdir("/proc")):
        fd_dir = f"/proc/{pid}/fd"
        try:
            fds = os.listdir(fd_dir)
        except OSError:
            continue  # process owned by another user, or already finished
        for fd in fds:
            try:
                target = os.readlink(f"{fd_dir}/{fd}")
            except OSError:
                continue
            if target.startswith("socket:["):
                inode = target[8:-1]
                if inode in sockets:
                    try:
                        user = pwd.getpwuid(os.stat(f"/proc/{pid}").st_uid).pw_name
                    except (KeyError, OSError):
                        user = "?"
                    result[sockets[inode]] = {
                        "process": _read(f"/proc/{pid}/comm"),
                        "pid": int(pid),
                        "user": user,
                        "command": _short_command(_read(f"/proc/{pid}/cmdline")),
                    }
    # Listening ports whose process we are not allowed to see (needs sudo)
    for port in sockets.values():
        result.setdefault(port, {"process": "hidden (run with sudo)",
                                 "pid": None, "user": "?", "command": ""})
    return result


def system_info():
    """Basic facts about this Linux machine, read from /proc."""
    info = {"Hostname": platform.node(), "Kernel": platform.release()}
    os_name = "Linux"
    for line in _read("/etc/os-release").splitlines():
        if line.startswith("PRETTY_NAME="):
            os_name = line.split("=", 1)[1].strip('"')
    info["OS"] = os_name
    info["CPU cores"] = os.cpu_count()
    mem = {}
    for line in _read("/proc/meminfo").splitlines():
        key, value = line.split(":", 1)
        mem[key] = int(value.split()[0])  # in kB
    if mem:
        info["RAM used"] = (f"{(mem['MemTotal'] - mem['MemAvailable']) / 1048576:.1f} / "
                            f"{mem['MemTotal'] / 1048576:.1f} GB")
    uptime = float(_read("/proc/uptime").split()[0] or 0)
    info["Uptime"] = f"{int(uptime // 3600)} h {int(uptime % 3600 // 60)} min"
    info["Processes"] = sum(1 for p in os.listdir("/proc") if p.isdigit())
    return info


def is_local(ip):
    """True if the target is this machine (so process info makes sense)."""
    import socket
    if ip.startswith("127.") or ip in ("::1", "0.0.0.0"):
        return True
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        mine = s.getsockname()[0]
        s.close()
        return ip == mine
    except OSError:
        return False


# ---------------- Process and thread details ----------------
#
# OS concepts used here:
#   /proc/<PID>/stat          -> state, parent PID, CPU time, number of threads
#   /proc/<PID>/status        -> memory the process is using (VmRSS)
#   /proc/<PID>/task/<TID>/   -> one folder for every thread of the process

CLOCK_TICKS = os.sysconf("SC_CLK_TCK")  # CPU time in /proc is counted in "ticks"

STATE_NAMES = {"R": "Running", "S": "Sleeping (waiting)", "D": "Waiting for disk",
               "Z": "Zombie", "T": "Stopped", "t": "Stopped (traced)", "I": "Idle", "X": "Dead"}


def _stat(path):
    """Read a stat file. Returns (name, fields after the name)."""
    text = _read(path)
    if ")" not in text:
        return "", []
    name = text[text.find("(") + 1:text.rfind(")")]
    return name, text[text.rfind(")") + 2:].split()


def _state(code):
    return f"{code} - {STATE_NAMES.get(code, 'Unknown')}"


def _duration(seconds):
    seconds = int(max(seconds, 0))
    if seconds < 60:
        return f"{seconds} s"
    if seconds < 3600:
        return f"{seconds // 60} min {seconds % 60} s"
    return f"{seconds // 3600} h {seconds % 3600 // 60} min"


def process_details(pid):
    """State, parent, threads, CPU time and memory of one process, or None."""
    name, f = _stat(f"/proc/{pid}/stat")
    if len(f) < 20:
        return None
    rss_kb = 0
    for line in _read(f"/proc/{pid}/status").splitlines():
        if line.startswith("VmRSS:"):
            rss_kb = int(line.split()[1])
    uptime = float(_read("/proc/uptime").split()[0] or 0)
    return {
        "PID": int(pid),
        "Name": name,
        "State": _state(f[0]),
        "Parent PID": int(f[1]),
        "Threads": int(f[17]),
        "CPU time (s)": round((int(f[11]) + int(f[12])) / CLOCK_TICKS, 2),
        "Memory (MB)": round(rss_kb / 1024, 1),
        "Running for": _duration(uptime - int(f[19]) / CLOCK_TICKS),
    }


def thread_states(pid=None):
    """Every thread of a process (default: PyScan itself) with its Linux state."""
    pid = pid or os.getpid()
    rows = []
    try:
        tids = os.listdir(f"/proc/{pid}/task")
    except OSError:
        return rows
    for tid in tids:
        name, f = _stat(f"/proc/{pid}/task/{tid}/stat")
        if len(f) > 12:
            rows.append({"TID": int(tid), "Thread name": name, "State": _state(f[0]),
                         "CPU time (s)": round((int(f[11]) + int(f[12])) / CLOCK_TICKS, 2)})
    return sorted(rows, key=lambda r: r["TID"])
