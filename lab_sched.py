# lab_sched.py
# OS Lab part 3: CPU scheduling simulator and the producer-consumer problem.

import threading
import time
from collections import deque
import altair as alt
import pandas as pd
import streamlit as st

JOBS_DEFAULT = pd.DataFrame({
    "Job": ["Scan Kali", "Scan Windows", "Grab banners", "Write report", "Save to DB"],
    "Arrival": [0, 1, 2, 3, 4], "Burst": [5, 3, 8, 6, 2], "Priority": [2, 1, 4, 3, 1],
})
ALGOS = ["FCFS", "SJF", "SRTF", "Priority", "Round Robin"]


def simulate(jobs, algo, quantum=2):
    """Return a list of (job, start, end) slices. jobs: list of dicts."""
    jobs = sorted(jobs, key=lambda j: (j["Arrival"], j["order"]))
    rem = {j["Job"]: j["Burst"] for j in jobs}
    t, slices, done = 0, [], set()

    def ready_at(now):
        return [j for j in jobs if j["Arrival"] <= now and j["Job"] not in done]

    if algo in ("FCFS", "SJF", "Priority"):                # non-preemptive
        key = {"FCFS": lambda j: (j["Arrival"], j["order"]),
               "SJF": lambda j: (j["Burst"], j["Arrival"], j["order"]),
               "Priority": lambda j: (j["Priority"], j["Arrival"], j["order"])}[algo]
        while len(done) < len(jobs):
            ready = ready_at(t)
            if not ready:
                nxt = min(j["Arrival"] for j in jobs if j["Job"] not in done)
                slices.append(("idle", t, nxt))
                t = nxt
                continue
            j = min(ready, key=key)
            slices.append((j["Job"], t, t + j["Burst"]))
            t += j["Burst"]
            done.add(j["Job"])
    elif algo == "SRTF":                                   # preemptive SJF, one time unit at a time
        while len(done) < len(jobs):
            ready = ready_at(t)
            if not ready:
                nxt = min(j["Arrival"] for j in jobs if j["Job"] not in done)
                slices.append(("idle", t, nxt))
                t = nxt
                continue
            j = min(ready, key=lambda x: (rem[x["Job"]], x["Arrival"], x["order"]))
            slices.append((j["Job"], t, t + 1))
            rem[j["Job"]] -= 1
            t += 1
            if rem[j["Job"]] == 0:
                done.add(j["Job"])
    else:                                                  # Round Robin
        queue, i = deque(), 0
        while len(done) < len(jobs):
            while i < len(jobs) and jobs[i]["Arrival"] <= t:
                queue.append(jobs[i])
                i += 1
            if not queue:
                slices.append(("idle", t, jobs[i]["Arrival"]))
                t = jobs[i]["Arrival"]
                continue
            j = queue.popleft()
            run = min(quantum, rem[j["Job"]])
            slices.append((j["Job"], t, t + run))
            t += run
            rem[j["Job"]] -= run
            while i < len(jobs) and jobs[i]["Arrival"] <= t:   # new arrivals go before the old job
                queue.append(jobs[i])
                i += 1
            if rem[j["Job"]] > 0:
                queue.append(j)
            else:
                done.add(j["Job"])

    merged = []                                            # join touching slices of the same job
    for s in slices:
        if merged and merged[-1][0] == s[0] and merged[-1][2] == s[1]:
            merged[-1] = (s[0], merged[-1][1], s[2])
        else:
            merged.append(s)
    return merged


def metrics(jobs, slices):
    rows = []
    for j in jobs:
        mine = [s for s in slices if s[0] == j["Job"]]
        finish, first = max(s[2] for s in mine), min(s[1] for s in mine)
        turnaround = finish - j["Arrival"]
        rows.append({"Job": j["Job"], "Arrival": j["Arrival"], "Burst": j["Burst"],
                     "Completion": finish, "Turnaround": turnaround,
                     "Waiting": turnaround - j["Burst"], "Response": first - j["Arrival"]})
    return pd.DataFrame(rows)


def render_scheduling():
    st.markdown("### CPU scheduling simulator")
    st.caption("Each row is a job (a process) that needs the CPU. Edit the table: arrival time, "
               "burst time (CPU time needed) and priority (smaller number = more important).")
    with st.form("cs_form"):
        st.markdown("**Step 1: edit the jobs, then press Submit**")
        table = st.data_editor(JOBS_DEFAULT, num_rows="dynamic", hide_index=True, key="cs_table",
                               width="stretch")
        c1, c2 = st.columns([3, 1])
        algos = c1.multiselect("Algorithms", ALGOS, default=ALGOS)
        quantum = c2.number_input("Round Robin quantum", 1, 20, 2)
        if st.form_submit_button("Submit", type="primary"):
            table = table.dropna().reset_index(drop=True)
            if table.empty or not algos:
                st.error("Add at least one job and choose an algorithm.")
            elif (table["Job"].duplicated().any() or (table["Burst"] < 1).any()
                  or (table["Arrival"] < 0).any()):
                st.error("Job names must be different, Burst ≥ 1 and Arrival ≥ 0.")
            else:
                st.session_state["cs_res"] = (table, algos, int(quantum))
    res = st.session_state.get("cs_res")
    if not res:
        st.info("Edit the job table if you want, then press **Submit** to see the result.")
        return
    table, algos, quantum = res
    st.markdown("**Step 2: result**")
    jobs = [{"Job": str(r.Job), "Arrival": int(r.Arrival), "Burst": int(r.Burst),
             "Priority": int(r.Priority), "order": i} for i, r in enumerate(table.itertuples())]

    gantt, summary, details = [], [], {}
    for a in algos:
        sl = simulate(jobs, a, quantum)
        m = metrics(jobs, sl)
        details[a] = m
        label = f"Round Robin (q={quantum})" if a == "Round Robin" else a
        summary.append({"Algorithm": label, "Avg waiting": round(m["Waiting"].mean(), 2),
                        "Avg turnaround": round(m["Turnaround"].mean(), 2),
                        "Avg response": round(m["Response"].mean(), 2)})
        gantt += [{"Algorithm": label, "Job": j, "Start": s, "End": e} for j, s, e in sl]

    summary = pd.DataFrame(summary)
    best = summary.loc[summary["Avg waiting"].idxmin(), "Algorithm"]
    st.success(f"Lowest average waiting time: **{best}**")
    st.dataframe(summary, hide_index=True, width="stretch")

    g = pd.DataFrame(gantt)
    order = list(summary["Algorithm"])
    bars = alt.Chart(g).mark_bar(stroke="white", strokeWidth=1).encode(
        x=alt.X("Start:Q", title="Time"), x2="End:Q",
        y=alt.Y("Algorithm:N", sort=order, title=None),
        color=alt.Color("Job:N", title="Job"),
        tooltip=["Algorithm", "Job", "Start", "End"])
    text = alt.Chart(g[g["End"] - g["Start"] >= 1]).mark_text(color="white", fontSize=10).encode(
        x=alt.X("mid:Q"), y=alt.Y("Algorithm:N", sort=order), text="Job:N"
    ).transform_calculate(mid="(datum.Start + datum.End) / 2")
    st.markdown("#### Gantt charts")
    st.altair_chart((bars + text).properties(height=60 * len(order)), width="stretch")

    pick = st.selectbox("Details for", list(details), key="cs_pick")
    st.dataframe(details[pick], hide_index=True, width="stretch")
    st.caption("Turnaround = completion − arrival. Waiting = turnaround − burst. "
               "Response = first time on the CPU − arrival.")


# ---------------- Producer-consumer ----------------

def run_pc(size, producers, consumers, items, p_delay, c_delay):
    """Scanner threads (producers) put open ports into a small buffer; banner
    threads (consumers) take them out. Semaphores stop overflow and underflow."""
    buf, mutex = deque(), threading.Lock()
    empty, full = threading.Semaphore(size), threading.Semaphore(0)
    stats = {"producer_waits": 0, "consumer_waits": 0, "produced": 0, "consumed": 0}
    trace, t0 = [(0.0, 0)], time.perf_counter()

    def producer(count):
        for _ in range(count):
            time.sleep(p_delay)                     # finding an open port
            if not empty.acquire(blocking=False):   # buffer full: must wait
                with mutex:
                    stats["producer_waits"] += 1
                empty.acquire()
            with mutex:
                buf.append("port")
                stats["produced"] += 1
                trace.append((time.perf_counter() - t0, len(buf)))
            full.release()

    def consumer():
        while True:
            if not full.acquire(blocking=False):    # buffer empty: must wait
                with mutex:
                    stats["consumer_waits"] += 1
                full.acquire()
            with mutex:
                item = buf.popleft()
                trace.append((time.perf_counter() - t0, len(buf)))
                if item is not None:
                    stats["consumed"] += 1
            empty.release()
            if item is None:                        # stop signal
                return
            time.sleep(c_delay)                     # grabbing the banner

    shares = [items // producers + (1 if i < items % producers else 0) for i in range(producers)]
    ps = [threading.Thread(target=producer, args=(n,)) for n in shares]
    cs = [threading.Thread(target=consumer) for _ in range(consumers)]
    for th in ps + cs:
        th.start()
    for th in ps:
        th.join()
    for _ in cs:                                    # one stop signal per consumer
        empty.acquire()
        with mutex:
            buf.append(None)
        full.release()
    for th in cs:
        th.join()
    return stats, trace, time.perf_counter() - t0


def render_producer_consumer():
    st.markdown("### Producer–consumer with semaphores")
    st.caption("Scanner threads (producers) find open ports and put them in a small buffer. "
               "Banner threads (consumers) take them out. Semaphore 'empty' counts free slots, "
               "'full' counts filled slots, and a mutex protects the buffer.")
    c1, c2, c3 = st.columns(3)
    size = c1.slider("Buffer size", 1, 20, 5, key="pc_size")
    producers = c2.slider("Producers", 1, 5, 2, key="pc_prod")
    consumers = c3.slider("Consumers", 1, 5, 1, key="pc_cons")
    c4, c5, c6 = st.columns(3)
    items = c4.slider("Items to produce", 10, 200, 60, key="pc_items")
    p_delay = c5.slider("Producer time per item (s)", 0.0, 0.2, 0.02, 0.01, key="pc_pd")
    c_delay = c6.slider("Consumer time per item (s)", 0.0, 0.2, 0.05, 0.01, key="pc_cd")
    if st.button("Run", type="primary", key="pc_run"):
        with st.spinner("Producing and consuming..."):
            st.session_state["pc_result"] = (run_pc(size, producers, consumers, items,
                                                    p_delay, c_delay), size)
    res = st.session_state.get("pc_result")
    if res:
        (stats, trace, took), size_used = res
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Produced", stats["produced"])
        m2.metric("Consumed", stats["consumed"])
        m3.metric("Producers blocked (full)", stats["producer_waits"])
        m4.metric("Consumers blocked (empty)", stats["consumer_waits"])
        df = pd.DataFrame(trace, columns=["Time (s)", "Items in buffer"])
        line = alt.Chart(df).mark_line(interpolate="step-after").encode(
            x="Time (s):Q", y=alt.Y("Items in buffer:Q", scale=alt.Scale(domain=[0, size_used + 1])))
        cap = alt.Chart(pd.DataFrame({"y": [size_used]})).mark_rule(
            color="#d32f2f", strokeDash=[4, 4]).encode(y="y:Q")
        st.altair_chart((line + cap).properties(height=260), width="stretch")
        st.caption(f"Red dashed line = buffer size ({size_used}). Finished in {took:.2f} s. "
                   "When producers are faster the buffer stays full and they block; "
                   "when consumers are faster it stays empty and they block.")
