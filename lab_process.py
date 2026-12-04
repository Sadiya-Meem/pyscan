# lab_process.py
# OS Lab part 2: control a process with signals and watch its state change,
# the process tree, zombie and orphan processes, and a race condition vs a mutex.

import os
import signal
import subprocess
import threading
import time
import pandas as pd
import streamlit as st
from linux_info import get_listening_processes, process_details, _stat

DIAGRAM_STATE = {"R": "Running", "S": "Waiting", "D": "Waiting", "I": "Waiting",
                 "T": "Stopped", "t": "Stopped", "Z": "Zombie", "X": "Terminated"}
SIGNALS = {"⏸️ Pause (SIGSTOP)": signal.SIGSTOP, "▶️ Resume (SIGCONT)": signal.SIGCONT,
           "⏹️ Terminate (SIGTERM)": signal.SIGTERM, "💀 Kill (SIGKILL)": signal.SIGKILL}


def _state_code(pid):
    name, f = _stat(f"/proc/{pid}/stat")
    return f[0] if f else None


def state_diagram(current):
    """Classic five-state process diagram (plus Stopped and Zombie), current state lit up."""
    nodes = ["New", "Ready", "Running", "Waiting", "Stopped", "Zombie", "Terminated"]
    edges = [("New", "Ready", "admitted"), ("Ready", "Running", "scheduled"),
             ("Running", "Ready", "time slice over"), ("Running", "Waiting", "waits for I/O"),
             ("Waiting", "Ready", "I/O done"), ("Running", "Stopped", "SIGSTOP"),
             ("Waiting", "Stopped", "SIGSTOP"), ("Stopped", "Ready", "SIGCONT"),
             ("Running", "Zombie", "exit / SIGTERM"), ("Waiting", "Zombie", "SIGTERM / SIGKILL"),
             ("Zombie", "Terminated", "parent calls wait()")]
    lines = ['digraph S {', 'rankdir=LR; bgcolor="white";',
             'node [fontname="Helvetica", fontsize=12, shape=circle, style=filled, width=1.1];',
             'edge [fontname="Helvetica", fontsize=9];']
    for n in nodes:
        fill = "#1f6feb" if n == current else "#f3f3f3"
        font = "white" if n == current else "black"
        lines.append(f'"{n}" [fillcolor="{fill}", fontcolor="{font}"];')
    for a, b, label in edges:
        lines.append(f'"{a}" -> "{b}" [label="{label}"];')
    lines.append("}")
    return "\n".join(lines)


def process_tree(pid):
    """Parents of the chosen process up to PID 1, and its children, as DOT."""
    parent, name = {}, {}
    for p in filter(str.isdigit, os.listdir("/proc")):
        n, f = _stat(f"/proc/{p}/stat")
        if f:
            parent[int(p)], name[int(p)] = int(f[1]), n
    chain, p = [], pid
    while p in parent and p not in chain:
        chain.append(p)
        p = parent[p]
    children = [c for c, par in parent.items() if par == pid][:12]
    lines = ['digraph T {', 'rankdir=TB; bgcolor="white";',
             'node [fontname="Helvetica", fontsize=11, shape=box, style="rounded,filled", fillcolor="#f3f3f3"];']
    for p in chain + children:
        fill = "#1f6feb" if p == pid else "#f3f3f3"
        font = "white" if p == pid else "black"
        lines.append(f'"{p}" [label="{name.get(p, "?")}\\nPID {p}", fillcolor="{fill}", fontcolor="{font}"];')
    for p in chain:
        if parent.get(p) in chain:
            lines.append(f'"{parent[p]}" -> "{p}";')
    for c in children:
        lines.append(f'"{pid}" -> "{c}";')
    lines.append("}")
    return "\n".join(lines)


def _children():
    return st.session_state.setdefault("lab_children", {})


def _start(kind):
    """Create a test process: a normal one, a zombie, or an orphan."""
    if kind == "test":
        p = subprocess.Popen(["sleep", "600"])
        _children()[p.pid] = ("sleep 600 (test process)", p)
    elif kind == "zombie":
        p = subprocess.Popen(["sleep", "1"])       # ends after 1 s; we never call wait()
        _children()[p.pid] = ("zombie demo (parent does not wait)", p)
    else:
        sh = subprocess.Popen(["sh", "-c", "sleep 600 & echo $!"], stdout=subprocess.PIPE, text=True)
        orphan = int(sh.stdout.readline())
        sh.wait()                                  # the parent shell exits right away
        _children()[orphan] = ("orphan (its parent shell exited)", None)
        p = orphan
    st.session_state["pc_pick"] = p if isinstance(p, int) else p.pid


def _send(pid, label):
    before, msg = _state_code(pid) or "gone", None
    try:
        os.kill(pid, SIGNALS[label])
        if before == "T" and SIGNALS[label] == signal.SIGTERM:
            os.kill(pid, signal.SIGCONT)           # a stopped process must wake up to handle SIGTERM
            msg = "SIGCONT also sent: a stopped process handles SIGTERM only after it wakes up."
        time.sleep(0.3)
        after = _state_code(pid) or "gone"
    except ProcessLookupError:
        after, msg = "gone", "The process does not exist any more."
    except PermissionError:
        after, msg = before, "Not allowed: the process belongs to another user."
    st.session_state.setdefault("pc_history", []).insert(0, {
        "Time": time.strftime("%H:%M:%S"), "PID": pid, "Signal": label.split(" ", 1)[1],
        "State before": before, "State after": after, "Note": msg or ""})


def _reap(pid):
    entry = _children().get(pid)
    if entry and entry[1] is not None:
        entry[1].wait()                            # parent collects the exit status
        st.session_state.setdefault("pc_history", []).insert(0, {
            "Time": time.strftime("%H:%M:%S"), "PID": pid, "Signal": "wait() by parent",
            "State before": "Z", "State after": "gone", "Note": "zombie removed"})


def render_process_control():
    st.markdown("### 🔄 Process control: signals, states, tree")
    st.caption("Pick a process, send it a Linux signal, and watch its state change in /proc.")
    b1, b2, b3 = st.columns(3)
    b1.button("➕ Start a test process", on_click=_start, args=("test",), key="pc_new")
    b2.button("🧟 Make a zombie", on_click=_start, args=("zombie",), key="pc_zombie")
    b3.button("👶 Make an orphan", on_click=_start, args=("orphan",), key="pc_orphan")

    options = {}
    for pid, (label, _) in _children().items():
        options[pid] = f"{pid} · {label}"
    for port, info in sorted(get_listening_processes().items()):
        if info.get("pid") and info["pid"] not in options and info["pid"] != os.getpid():
            options[info["pid"]] = f"{info['pid']} · {info['process']} (port {port})"
    choice = st.selectbox("Process", ["Type a PID"] + list(options),
                          format_func=lambda k: options.get(k, k), key="pc_pick")
    pid = int(st.number_input("PID", 2, 4194304, 2, key="pc_pid")) if choice == "Type a PID" else choice

    @st.fragment(run_every=1)
    def live():
        code = _state_code(pid)
        d = process_details(pid) if code else None
        left, right = st.columns([3, 2])
        with left:
            st.graphviz_chart(state_diagram(DIAGRAM_STATE.get(code, "Terminated")))
            st.caption("Linux shows Ready and Running both as R. S = waiting (sleeping), "
                       "T = stopped, Z = zombie.")
        with right:
            if d:
                st.metric("State now", d["State"])
                st.dataframe(pd.DataFrame({"": list(d), "Value": [str(v) for v in d.values()]}),
                             hide_index=True, width="stretch")
            else:
                st.metric("State now", "Terminated")
                st.caption("This PID is not running.")
        if pid in (1, os.getpid()):
            st.warning("PyScan will not send signals to itself or to PID 1.")
        else:
            cols = st.columns(len(SIGNALS) + 1)
            for i, label in enumerate(SIGNALS):
                cols[i].button(label, on_click=_send, args=(pid, label), key=f"pc_sig_{i}",
                               disabled=code is None)
            entry = _children().get(pid)
            cols[-1].button("🧹 Reap (parent wait)", on_click=_reap, args=(pid,), key="pc_reap",
                            disabled=not (code == "Z" and entry and entry[1] is not None))
        if code == "Z":
            st.info("🧟 Zombie: the process has finished, but its parent (PyScan) has not "
                    "collected its exit status with wait(). Press Reap to remove it.")
        entry = _children().get(pid)
        if d and entry and entry[1] is None:
            st.info(f"👶 Orphan: its parent shell has exited, so Linux gave it a new parent, "
                    f"PID {d['Parent PID']} (init or the session manager adopts orphans).")
        if code:
            with st.expander("🌳 Process tree (parents up to PID 1, and children)"):
                st.graphviz_chart(process_tree(pid))
        hist = st.session_state.get("pc_history")
        if hist:
            st.dataframe(pd.DataFrame(hist), hide_index=True, width="stretch")

    live()


# ---------------- Race condition vs mutex ----------------

def count_up(threads, times, use_lock):
    """All threads add 1 to the same counter. Returns (final value, seconds)."""
    shared = {"count": 0}
    lock = threading.Lock()

    def work():
        for _ in range(times):
            if use_lock:
                with lock:                         # critical section: one thread at a time
                    value = shared["count"]
                    time.sleep(0)
                    shared["count"] = value + 1
            else:
                value = shared["count"]            # 1. read
                time.sleep(0)                      # 2. the OS may switch threads right here
                shared["count"] = value + 1        # 3. write (may overwrite another's update)

    t0 = time.perf_counter()
    pool = [threading.Thread(target=work) for _ in range(threads)]
    for th in pool:
        th.start()
    for th in pool:
        th.join()
    return shared["count"], time.perf_counter() - t0


def render_race():
    st.markdown("### 🏁 Race condition vs mutex (lock)")
    st.caption("Many threads add 1 to one shared counter, like counting scanned ports. "
               "count = count + 1 is really three steps: read, add, write.")
    c1, c2 = st.columns(2)
    threads = c1.slider("Threads", 2, 50, 10, key="rc_threads")
    times = c2.select_slider("Additions per thread", [100, 500, 1000, 2000, 5000], 1000,
                             key="rc_times")
    if st.button("▶️ Run both", type="primary", key="rc_run"):
        with st.spinner("Counting..."):
            bad, t_bad = count_up(threads, times, use_lock=False)
            good, t_good = count_up(threads, times, use_lock=True)
        st.session_state["rc_result"] = (threads * times, bad, t_bad, good, t_good)
    res = st.session_state.get("rc_result")
    if res:
        expected, bad, t_bad, good, t_good = res
        m1, m2, m3 = st.columns(3)
        m1.metric("Expected", f"{expected:,}")
        m2.metric("Without lock", f"{bad:,}", f"{bad - expected:,} lost", delta_color="inverse")
        m3.metric("With lock (mutex)", f"{good:,}", "0 lost" if good == expected else
                  f"{good - expected:,}", delta_color="off")
        st.dataframe(pd.DataFrame({
            "Version": ["Without lock", "With lock"], "Final count": [bad, good],
            "Lost updates": [expected - bad, expected - good],
            "Time (s)": [round(t_bad, 3), round(t_good, 3)]}), hide_index=True, width="stretch")
        st.caption("Without the lock, two threads read the same value and both write value + 1, "
                   "so one addition is lost. The lock makes read-add-write one critical section. "
                   "It is correct but a little slower, because threads take turns.")
        st.code("with lock:                 # only one thread inside at a time\n"
                "    value = count\n"
                "    count = value + 1", language="python")
