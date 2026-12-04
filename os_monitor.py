# os_monitor.py
# Frontend for the OS view: shows how the worker threads ran during a scan,
# and the live state of processes and threads read from /proc.

import os
import altair as alt
import pandas as pd
import streamlit as st
from linux_info import get_listening_processes, process_details, thread_states

STATUS_ICON = {"running": "▶️ running", "waiting": "⏳ waiting for next port",
               "finished": "✅ finished"}


def _order(name):
    """worker_12 -> 12, so threads are listed in number order."""
    try:
        return int(name.rsplit("_", 1)[1])
    except (IndexError, ValueError):
        return 0


def live_table(tracker, os_threads):
    """What every worker thread is doing right now (used while a scan runs)."""
    linux_state = {t["TID"]: t["State"] for t in os_threads}
    rows = []
    for name, info in sorted(tracker.snapshot().items(), key=lambda kv: _order(kv[0])):
        rows.append({"Thread": name, "Linux TID": info["tid"],
                     "Now checking port": info["port"],
                     "Status": STATUS_ICON.get(info["status"], info["status"]),
                     "Linux state": linux_state.get(info["tid"], "-"),
                     "Ports done": info["done"], "Open found": info["open"]})
    return pd.DataFrame(rows)


def render_os_tab(view):
    """The '⚙️ Threads & Processes' tab."""
    st.markdown("### How the threads worked in the last scan")
    if not view or not view["events"]:
        st.info("Run a scan first. Every worker thread's work will be shown here.")
    else:
        ev = pd.DataFrame(view["events"])
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Worker threads asked for", view["threads"])
        c2.metric("Threads that got work", ev["thread"].nunique())
        c3.metric("Ports checked", f"{len(ev):,}")
        c4.metric("Most Linux threads in PyScan", view["peak"])
        st.caption(f"Target {view['ip']} · scan took {view['time']:.2f} s. "
                   "Each worker is a real Linux thread with its own TID.")

        # 1. Which thread started first
        st.markdown("#### Execution order (first 15 port checks)")
        first = ev.sort_values("start_ms").head(15).reset_index(drop=True)
        st.dataframe(pd.DataFrame({
            "#": first.index + 1, "Thread": first["thread"], "Linux TID": first["tid"],
            "Port": first["port"], "Started (ms)": first["start_ms"].round(2),
            "Finished (ms)": first["end_ms"].round(2),
            "Took (ms)": (first["end_ms"] - first["start_ms"]).round(2),
            "Result": first["open"].map({True: "🟢 open", False: "closed"}),
        }), hide_index=True, width="stretch")

        # 2. Summary per thread
        st.markdown("#### Work done by each thread")
        total_ms = max(ev["end_ms"].max(), 0.001)
        g = ev.assign(busy=ev["end_ms"] - ev["start_ms"]).groupby("thread")
        summary = pd.DataFrame({
            "Linux TID": g["tid"].first(), "Ports checked": g.size(),
            "Open found": g["open"].sum(), "First start (ms)": g["start_ms"].min().round(1),
            "Last finish (ms)": g["end_ms"].max().round(1),
            "Busy (%)": (g["busy"].sum() / total_ms * 100).round(1),
        }).reset_index().rename(columns={"thread": "Thread"})
        summary = summary.sort_values("Thread", key=lambda s: s.map(_order))
        st.dataframe(summary, hide_index=True, width="stretch")
        st.caption("Busy (%) = share of the scan time the thread spent inside a port check "
                   "(including time waiting for the network or for its turn on the CPU).")

        # 3. Timeline (Gantt chart)
        st.markdown("#### Timeline: when each thread was working")
        names = sorted(ev["thread"].unique(), key=_order)[:30]
        part = ev[ev["thread"].isin(names)].sort_values("start_ms").head(3000).copy()
        span = max(part["end_ms"].max() - part["start_ms"].min(), 0.001)
        part["end_draw"] = part[["end_ms"]].max(axis=1).clip(lower=part["start_ms"] + span * 0.004)
        part["Result"] = part["open"].map({True: "open", False: "closed"})
        chart = alt.Chart(part).mark_bar().encode(
            x=alt.X("start_ms:Q", title="Time since the scan started (ms)"),
            x2="end_draw:Q",
            y=alt.Y("thread:N", sort=names, title="Thread"),
            color=alt.Color("Result:N", scale=alt.Scale(domain=["closed", "open"],
                                                        range=["#8aa0b8", "#d32f2f"])),
            tooltip=["thread", "tid", "port", alt.Tooltip("start_ms:Q", format=".2f"),
                     alt.Tooltip("end_ms:Q", format=".2f"), "Result"],
        ).properties(height=max(160, 22 * len(names)))
        st.altair_chart(chart, width="stretch")
        note = "Each bar is one port check. Red = open port."
        if len(part) < len(ev):
            note += f" Showing the first {len(part):,} of {len(ev):,} checks"
            note += " (and at most 30 threads)." if len(names) == 30 else "."
        st.caption(note)

    # 4. Processes right now
    st.divider()
    st.markdown("### Processes right now (from /proc)")
    me = os.getpid()
    rows, seen = [], set()
    for pid, role in [(me, "PyScan (this app)")] + [
            (i["pid"], f"listening on port {port}")
            for port, i in sorted(get_listening_processes().items()) if i.get("pid")]:
        if pid in seen:
            continue
        seen.add(pid)
        d = process_details(pid)
        if d:
            rows.append({"Role": role, **d})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.caption("States: R = Running on the CPU · S = Sleeping, waiting for something "
               "(e.g. a network connection) · D = waiting for disk · Z = Zombie, finished "
               "but not yet cleaned up by its parent · T = Stopped.")

    st.markdown(f"#### Threads inside PyScan right now (PID {me})")
    st.dataframe(pd.DataFrame(thread_states(me)), hide_index=True, width="stretch")
    st.button("🔄 Refresh processes", key="refresh_os")
