# app.py
# Frontend: PyScan security dashboard built with Streamlit.

import os
import signal
import time
import pandas as pd
import streamlit as st
from streamlit import config as st_config
from scanner import (validate_input, scan_range, grab_banners,
                     discover_hosts, my_network, ScanTracker, host_is_up)
from services import COMMON_PORTS, RISK_ICON, get_service, get_risk, security_score
from database import init_db, save_scan, get_previous, get_history, clear_history
from linux_info import get_listening_processes, system_info, is_local, thread_states
from report import make_report
from os_monitor import live_table, render_os_tab
from tools import render_benchmark_tab, render_monitor_tab
from vulns import check_banner
from os_lab import render_os_lab

st.set_page_config(page_title="PyScan", layout="wide")
init_db()


GRADE_COLOUR = {"A": "#2e9e5b", "B": "#7cb342", "C": "#f2a900", "D": "#ef6c00", "F": "#d32f2f"}

if "target_ip" not in st.session_state:
    st.session_state["target_ip"] = "127.0.0.1"


def use_as_target(host):
    """Called when a discovered host is chosen as the scan target."""
    st.session_state["target_ip"] = host


def stop_process(pid, port):
    """'Fix it' button: ask Linux to stop a process with the SIGTERM signal."""
    try:
        os.kill(pid, signal.SIGTERM)
        st.session_state["fix_msg"] = ("ok", f"Sent SIGTERM to PID {pid} (port {port}). "
                                             "Scanning again to check...")
        st.session_state["auto_rescan"] = True
    except ProcessLookupError:
        st.session_state["fix_msg"] = ("ok", f"PID {pid} had already stopped.")
        st.session_state["auto_rescan"] = True
    except PermissionError:
        st.session_state["fix_msg"] = ("err", f"Not allowed to stop PID {pid}: it belongs to "
                                              f"another user. Try in a terminal: sudo kill {pid}")


# ---------- Sidebar: scan settings ----------
st.sidebar.title("PyScan")
st.sidebar.caption("Linux Network Security Auditor. "
                   "For authorised use only: scan your own machine or lab VMs.")
ip = st.sidebar.text_input("Target IP address", key="target_ip")
mode = st.sidebar.radio("Scan type", ["Quick (common ports)", "Custom range",
                                      "Full (all 65,535 ports)"])
start, end = 1, 1024
if mode == "Custom range":
    start = st.sidebar.number_input("Start port", 1, 65535, 1)
    end = st.sidebar.number_input("End port", 1, 65535, 1024)
threads = st.sidebar.slider("Threads (ports checked at the same time)", 1, 500, 200)
detect = st.sidebar.checkbox("Detect service versions (banner grabbing)", value=True)
run = st.sidebar.button("Start Scan", type="primary", width="stretch")
if st.session_state.pop("auto_rescan", False):   # set by the 'Fix it' button
    run = True
    time.sleep(0.3)                               # give the stopped process a moment to exit

with st.sidebar.expander("This Linux system"):
    for key, value in system_info().items():
        st.write(f"**{key}:** {value}")

# ---------- Theme: light / dark mode, accent colour and font size ----------
ACCENTS = {"Red": "#ff4b4b", "Blue": "#1f6feb", "Green": "#2e9e5b",
           "Purple": "#8250df", "Orange": "#ef6c00"}
SIZES = {"Normal": 16, "Large": 18, "Extra large": 20}
with st.sidebar.expander("Theme", expanded=False):
    now_dark = st_config.get_option("theme.base") == "dark"
    theme_mode = st.radio("Mode", ["Light", "Dark"], index=1 if now_dark else 0,
                    horizontal=True, key="theme_mode")
    now_accent = st_config.get_option("theme.primaryColor")
    accent = st.selectbox("Accent colour", list(ACCENTS), key="theme_accent",
                          index=list(ACCENTS.values()).index(now_accent) if now_accent in ACCENTS.values() else 0)
    now_size = st_config.get_option("theme.baseFontSize")
    size = st.radio("Font size", list(SIZES), horizontal=True, key="theme_size",
                    index=list(SIZES.values()).index(now_size) if now_size in SIZES.values() else 1)
want = {"theme.base": theme_mode.lower(), "theme.primaryColor": ACCENTS[accent],
        "theme.baseFontSize": SIZES[size]}
if any(st_config.get_option(k) != v for k, v in want.items()):
    for k, v in want.items():
        st_config.set_option(k, v)
    st.rerun()

st.title("PyScan: Linux Network Security Auditor")

# ---------- Run a scan ----------
if run:
    if mode == "Quick (common ports)":
        ports, label = sorted(COMMON_PORTS), "Quick"
        error = validate_input(ip, 1, 1)
    elif mode == "Custom range":
        ports, label = list(range(int(start), int(end) + 1)), f"{int(start)}-{int(end)}"
        error = validate_input(ip, int(start), int(end))
    else:
        ports, label = list(range(1, 65536)), "Full"
        error = validate_input(ip, 1, 1)

    if error:
        st.error(error)
    else:
        bar = st.progress(0.0, text=f"Scanning {len(ports):,} ports with {threads} threads...")
        live_title = st.empty()
        live_title.markdown("##### Live thread monitor")
        live_note = st.empty()
        live_box = st.empty()
        tracker = ScanTracker()
        peak = [0]

        def on_progress(fraction):
            # Runs every ~0.3 s during the scan: update the bar and the thread table.
            bar.progress(fraction, text=f"Scanning {len(ports):,} ports with {threads} threads...")
            os_threads = thread_states()
            peak[0] = max(peak[0], len(os_threads))
            live_note.caption(f"Linux threads inside the PyScan process right now: "
                              f"{len(os_threads)} (main thread + Streamlit + workers)")
            live_box.dataframe(live_table(tracker, os_threads), hide_index=True,
                               width="stretch", height=280)

        t0 = time.time()
        open_ports = scan_range(ip, ports, threads=threads, progress=on_progress, tracker=tracker)
        took = time.time() - t0
        bar.empty()
        live_title.empty()
        live_note.empty()
        live_box.empty()
        st.session_state["os_view"] = {"ip": ip, "threads": threads, "time": took,
                                       "peak": peak[0], "events": tracker.events}

        banners = {}
        if detect and open_ports:
            with st.spinner("Reading service versions..."):
                banners = grab_banners(ip, open_ports)

        # Compare with the last scan of the same target and scan type.
        previous = get_previous(ip, label)
        new_ports = sorted(set(open_ports) - set(previous)) if previous is not None else []
        closed_ports = sorted(set(previous) - set(open_ports)) if previous is not None else []

        # Did the host answer at all? If no port is open, check whether it at least
        # refused us (= it is switched on) or stayed completely silent (= offline).
        answered = bool(open_ports) or host_is_up(ip)
        if answered:
            score, grade = security_score([get_risk(p)[0] for p in open_ports])
            colour, score_text = GRADE_COLOUR[grade], f"{score} / 100"
        else:
            score, grade, colour, score_text = None, "?", "#8a8a8a", "no answer"
        save_scan(ip, label, len(ports), open_ports, score, grade, took)
        st.session_state["result"] = {
            "ip": ip, "label": label, "total": len(ports), "open": open_ports,
            "time": took, "threads": threads, "score": score, "grade": grade,
            "colour": colour, "score_text": score_text, "answered": answered,
            "banners": banners,
            "first_scan": previous is None, "new": new_ports, "closed": closed_ports,
        }

tab_scan, tab_os, tab_bench, tab_mon, tab_net, tab_proc, tab_history, tab_lab = st.tabs(
    ["Scan Result", "Threads & Processes", "Thread Benchmark", "Live Monitor",
     "Network Discovery", "Linux Processes", "Scan History", "OS Lab"])

# ---------- Tab 1: latest result ----------
with tab_scan:
    fix = st.session_state.pop("fix_msg", None)
    if fix:
        (st.success if fix[0] == "ok" else st.error)(fix[1])
    result = st.session_state.get("result")
    if not result:
        st.info("Choose a target and scan type in the left sidebar, then press **Start Scan**.")
    else:
        local = is_local(result["ip"])
        procs = get_listening_processes() if local else {}
        rows = []
        for p in result["open"]:
            risk, advice = get_risk(p)
            info = procs.get(p, {})
            pid = f" (PID {info['pid']})" if info.get("pid") else ""
            issues = check_banner(result["banners"].get(p, ""))
            rows.append({"Port": p, "Service": get_service(p), "Risk": risk,
                         "Version / Banner": result["banners"].get(p, "") or "-",
                         "Known issues": " · ".join(f"[{s}] {m}" for s, m in issues) or "-",
                         "Process": (info.get("process", "-") + pid) if local else "remote host",
                         "Advice": advice})
        high = sum(r["Risk"] == "High" for r in rows)
        issue_count = sum(r["Known issues"] != "-" for r in rows)
        speed = result["total"] / max(result["time"], 0.001)

        st.subheader(f"Target: {result['ip']}")
        grade_col, c1, c2, c3, c4 = st.columns([1.3, 1, 1, 1, 1])
        colour = result["colour"]
        grade_col.markdown(
            f"<div style='border:3px solid {colour};border-radius:12px;padding:6px;"
            f"text-align:center'><div style='font-size:13px'>Security score</div>"
            f"<div style='font-size:42px;font-weight:700;color:{colour};line-height:1.1'>"
            f"{result['grade']}</div><div style='font-size:15px'>{result['score_text']}"
            f"</div></div>", unsafe_allow_html=True)
        c1.metric("Ports scanned", f"{result['total']:,}")
        c2.metric("Open ports", len(rows))
        c3.metric("High risk", high)
        c4.metric("Time taken", f"{result['time']:.1f} s",
                  f"{speed:,.0f} ports/s · {result['threads']} threads", delta_color="off")

        # Change alert
        if result["first_scan"]:
            st.info("First scan of this target with this scan type. "
                    "Scan again later to see what changed.")
        elif result["new"] or result["closed"]:
            if result["new"]:
                st.warning("**New open ports since the last scan:** "
                           + ", ".join(f"{p} ({get_service(p)})" for p in result["new"]))
            if result["closed"]:
                st.info("**Closed since the last scan:** "
                        + ", ".join(f"{p} ({get_service(p)})" for p in result["closed"]))
        else:
            st.caption("No change since the last scan of this target.")

        if not result["answered"]:
            st.warning("**This host did not answer at all.** It may be switched off, the "
                       "address may be wrong, or a firewall may be silently blocking everything. "
                       "No security grade is given, because we could not test it.")
        elif not rows:
            st.success("No open ports found. The host is on, and every scanned port is closed.")
        else:
            if high:
                st.error(f"{high} high-risk port(s) are open. Read the advice in the table.")
            else:
                st.success("No high-risk ports are open.")
            if issue_count:
                st.warning(f"Known problems found in {issue_count} service version(s). "
                           "See the 'Known issues' column.")

            left, right = st.columns([2.4, 1])
            with left:
                st.markdown("#### Open ports")
                table = pd.DataFrame(rows)
                table["Risk"] = table["Risk"].map(RISK_ICON)
                st.dataframe(table, hide_index=True, width="stretch",
                             column_config={"Advice": st.column_config.TextColumn(width="large"),
                                            "Known issues": st.column_config.TextColumn(width="large")})
            with right:
                st.markdown("#### Ports by risk level")
                counts = pd.DataFrame({
                    "Risk": ["High", "Medium", "Low"],
                    "Ports": [sum(r["Risk"] == k for r in rows)
                              for k in ["High", "Medium", "Low"]],
                }).set_index("Risk")
                st.bar_chart(counts, color="#e8833a")

            # Fix it: stop the program behind a risky port (only on this machine)
            fixable = [(p, procs[p]) for p in result["open"]
                       if local and procs.get(p, {}).get("pid")
                       and procs[p]["pid"] != os.getpid() and get_risk(p)[0] != "Low"]
            if fixable:
                st.markdown("#### Fix it")
                st.caption("Stop the program that keeps a risky port open. PyScan sends it "
                           "the SIGTERM signal (Linux's polite 'please stop'), then scans again.")
                for p, info in fixable:
                    col_a, col_b = st.columns([4, 1])
                    col_a.write(f"**{p}** · {get_service(p)} · {RISK_ICON[get_risk(p)[0]]} · "
                                f"{info['process']} (PID {info['pid']})")
                    col_b.button("Stop process", key=f"kill_{p}_{info['pid']}",
                                 on_click=stop_process, args=(info["pid"], p))
                with st.expander("Or block the ports with the Linux firewall (needs sudo)"):
                    st.code("\n".join(f"sudo iptables -A INPUT -p tcp --dport {p} -j DROP"
                                       for p, _ in fixable)
                            + "\n# undo the same rules:\n"
                            + "\n".join(f"sudo iptables -D INPUT -p tcp --dport {p} -j DROP"
                                         for p, _ in fixable), language="bash")

            d1, d2 = st.columns(2)
            d1.download_button("Download result (CSV)",
                               table.to_csv(index=False).encode(),
                               file_name=f"pyscan_{result['ip']}.csv", mime="text/csv",
                               width="stretch")
            d2.download_button("Download security report (HTML)",
                               make_report(result, rows, system_info()).encode(),
                               file_name=f"pyscan_report_{result['ip']}.html",
                               mime="text/html", width="stretch")
            st.caption("Tip: open the HTML report in Firefox and press Ctrl+P to save it as PDF.")

# ---------- Tab 2: how the threads and processes worked ----------
with tab_os:
    render_os_tab(st.session_state.get("os_view"))

# ---------- Tab 3 and 4: benchmark and live monitor ----------
with tab_bench:
    render_benchmark_tab()

with tab_mon:
    render_monitor_tab()

# ---------- Tab 5: find live hosts on the network ----------
with tab_net:
    my_ip, my_net = my_network()
    st.markdown(f"Find which computers are switched on in a network. "
                f"This machine is **{my_ip}**. Only scan networks you own or your lab network.")
    network = st.text_input("Network to search (CIDR)", my_net)
    if st.button("Discover hosts"):
        try:
            size = sum(1 for _ in __import__("ipaddress").ip_network(network, strict=False).hosts())
        except ValueError:
            size = -1
        if size < 1:
            st.error("Write the network like 192.168.1.0/24.")
        elif size > 1024:
            st.error("Network too large. Use /22 or smaller (at most 1024 hosts).")
        else:
            bar = st.progress(0.0, text=f"Checking {size} addresses...")
            t0 = time.time()
            st.session_state["hosts"] = discover_hosts(network, progress=bar.progress)
            st.session_state["hosts_info"] = (network, size, time.time() - t0)
            bar.empty()

    hosts = st.session_state.get("hosts")
    if hosts is not None:
        net, size, took = st.session_state["hosts_info"]
        st.success(f"Found **{len(hosts)}** live host(s) in {net} "
                   f"({size} addresses checked in {took:.1f} s).")
        for h in hosts:
            col_a, col_b = st.columns([3, 1])
            tag = " (this machine)" if h == my_ip else ""
            col_a.write(f"**{h}**{tag}")
            col_b.button("Scan this host", key=f"use_{h}", on_click=use_as_target, args=(h,))
        if hosts:
            st.caption("'Scan this host' puts the IP in the sidebar. Then press Start Scan.")

# ---------- Tab 6: all listening sockets from /proc ----------
with tab_proc:
    st.markdown("Every program on **this Linux machine** that is waiting for network "
                "connections, read directly from the kernel (`/proc/net/tcp` and "
                "`/proc/<PID>/fd`).")
    procs = get_listening_processes()
    if not procs:
        st.info("No listening sockets found.")
    else:
        prows = [{"Port": port, "Service": get_service(port), "Risk": RISK_ICON[get_risk(port)[0]],
                  "Process": i["process"], "PID": str(i["pid"] or "-"), "User": i["user"],
                  "Command": i["command"]}
                 for port, i in sorted(procs.items())]
        st.dataframe(pd.DataFrame(prows), hide_index=True, width="stretch")
        st.caption("Tip: processes of other users show as hidden. "
                   "Run PyScan with sudo to see all of them.")
    st.button("Refresh")

# ---------- Tab 7: history from the database ----------
with tab_history:
    history = get_history()
    if not history:
        st.info("No scans saved yet.")
    else:
        hist = pd.DataFrame(history, columns=[
            "Time", "Target", "Scan type", "Ports scanned", "Open count",
            "Open ports", "Score", "Grade", "Duration (s)"])
        hist["Open ports"] = hist["Open ports"].str.strip("[]")
        st.dataframe(hist, hide_index=True, width="stretch")
        st.markdown("#### Security score over time")
        st.line_chart(hist[::-1].reset_index(drop=True)["Score"], color="#2563a8")
        if st.button("Clear history"):
            clear_history()
            st.rerun()

# ---------- Tab 8: OS Lab ----------
with tab_lab:
    render_os_lab()
