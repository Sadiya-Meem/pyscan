# tools.py
# Two extra tools for the dashboard:
#   1. Thread benchmark: the same scan with different thread counts, timed.
#   2. Live monitor: watches /proc/net/tcp and alerts when a port opens or closes.

import subprocess
import time
import altair as alt
import pandas as pd
import streamlit as st
from scanner import scan_range, validate_input
from services import get_service, get_risk
from linux_info import get_listening_processes

PRESETS = {
    "Waiting target: 192.0.2.1, ports 1-100 (nobody answers, every check waits 0.5 s)":
        ("192.0.2.1", 1, 100),
    "Own machine: 127.0.0.1, ports 1-20000 (answers instantly, no waiting)":
        ("127.0.0.1", 1, 20000),
}


# ---------------- 1. Thread benchmark ----------------

def render_benchmark_tab():
    st.markdown("### Thread benchmark: do more threads always mean faster?")
    st.caption("Runs the same scan several times, each time with a different number of "
               "threads, and compares the time.")
    preset = st.radio("Test", list(PRESETS) + ["Custom"], key="bm_preset")
    if preset == "Custom":
        c1, c2, c3 = st.columns(3)
        ip = c1.text_input("Target", "127.0.0.1", key="bm_ip")
        start = c2.number_input("Start port", 1, 65535, 1, key="bm_start")
        end = c3.number_input("End port", 1, 65535, 1000, key="bm_end")
    else:
        ip, start, end = PRESETS[preset]
    counts = st.multiselect("Thread counts to compare", [1, 2, 5, 10, 20, 50, 100, 200, 500],
                            default=[1, 5, 10, 50, 100, 200], key="bm_counts")
    st.caption("The waiting test takes about a minute, because 1 thread alone needs 100 × 0.5 s.")

    if st.button("▶️ Run benchmark", key="bm_run"):
        error = validate_input(ip, int(start), int(end))
        if error:
            st.error(error)
        elif not counts:
            st.error("Choose at least one thread count.")
        else:
            ports = list(range(int(start), int(end) + 1))
            rows = []
            bar = st.progress(0.0)
            for i, n in enumerate(sorted(counts)):
                bar.progress(i / len(counts),
                             text=f"Scanning {len(ports):,} ports of {ip} with {n} thread(s)...")
                t0 = time.perf_counter()
                found = scan_range(ip, ports, threads=n)
                rows.append({"Threads": n, "Time (s)": round(time.perf_counter() - t0, 3),
                             "Open ports": len(found)})
            bar.empty()
            st.session_state["bm_result"] = {"ip": ip, "ports": len(ports), "rows": rows}

    res = st.session_state.get("bm_result")
    if res:
        df = pd.DataFrame(res["rows"])
        first = df["Time (s)"].iloc[0]
        df["Speed-up"] = (first / df["Time (s)"].clip(lower=0.0001)).round(1).astype(str) + "×"
        best = df.loc[df["Time (s)"].idxmin()]
        st.success(f"Fastest: **{int(best['Threads'])} threads**, {best['Time (s)']} s "
                   f"for {res['ports']:,} ports of {res['ip']}.")
        chart = alt.Chart(df).mark_line(point=True).encode(
            x=alt.X("Threads:Q", scale=alt.Scale(type="log"), title="Threads (log scale)"),
            y=alt.Y("Time (s):Q", title="Scan time (seconds)"),
            tooltip=["Threads", "Time (s)", "Speed-up"],
        ).properties(height=300)
        st.altair_chart(chart, width="stretch")
        st.dataframe(df, hide_index=True, width="stretch")
        st.caption("Waiting target: threads wait at the same time, so more threads = much faster. "
                   "Own machine: answers come instantly, so extra threads only add overhead "
                   "(creating them and context switching on a few CPU cores).")


# ---------------- 2. Live monitor ----------------

def _notify(title, text):
    """Show a pop-up on the Kali desktop (uses the notify-send program)."""
    try:
        subprocess.run(["notify-send", "-u", "critical", "-a", "PyScan", title, text],
                       timeout=3, check=False)
    except (OSError, subprocess.SubprocessError):
        pass


def _who(info):
    return f"{info['process']} (PID {info['pid']})" if info.get("pid") else info["process"]


def render_monitor_tab():
    st.markdown("### Live monitor: alert when a port opens or closes")
    st.caption("Like a small intrusion detection system. Every 3 seconds PyScan reads "
               "/proc/net/tcp and compares it with the last look. If a program opens a new "
               "port, an alert pops up on the Kali desktop.")
    on = st.session_state.get("mon_on", False)
    c1, c2 = st.columns(2)
    if not on and c1.button("▶️ Start monitoring", type="primary", key="mon_start"):
        st.session_state["mon_on"] = True
        st.session_state["mon_prev"] = get_listening_processes()
        st.session_state["mon_events"] = [{"Time": time.strftime("%H:%M:%S"),
                                           "Event": "▶️ started", "Port": "", "Service": "",
                                           "Risk": "", "Process": ""}]
        st.rerun()
    if on and c1.button("⏹️ Stop monitoring", key="mon_stop"):
        st.session_state["mon_on"] = False
        st.rerun()
    desktop = c2.checkbox("Desktop notification", value=True, key="mon_notify")

    @st.fragment(run_every=3 if st.session_state.get("mon_on") else None)
    def watcher():
        if st.session_state.get("mon_on"):
            now = time.strftime("%H:%M:%S")
            cur = get_listening_processes()
            prev = st.session_state.get("mon_prev", {})
            events = st.session_state["mon_events"]
            for port in sorted(set(cur) - set(prev)):
                risk = get_risk(port)[0]
                events.insert(0, {"Time": now, "Event": "🆕 opened", "Port": port,
                                  "Service": get_service(port), "Risk": risk,
                                  "Process": _who(cur[port])})
                if desktop:
                    _notify(f"PyScan: port {port} opened",
                            f"{get_service(port)} ({risk} risk) by {_who(cur[port])}")
            for port in sorted(set(prev) - set(cur)):
                events.insert(0, {"Time": now, "Event": "✅ closed", "Port": port,
                                  "Service": get_service(port), "Risk": get_risk(port)[0],
                                  "Process": _who(prev[port])})
                if desktop:
                    _notify(f"PyScan: port {port} closed", f"{get_service(port)} stopped")
            st.session_state["mon_prev"] = cur
            st.info(f"🟢 Monitoring · {len(cur)} listening port(s) right now · last check {now}")
        else:
            st.caption("Monitoring is off.")
        if st.session_state.get("mon_events"):
            st.dataframe(pd.DataFrame(st.session_state["mon_events"]),
                         hide_index=True, width="stretch")

    watcher()
