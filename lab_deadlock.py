# lab_deadlock.py
# OS Lab part 1: a real deadlock with real threads and locks, drawn as a
# Resource Allocation Graph, plus the Banker's algorithm (deadlock avoidance).

import threading
import time
import pandas as pd
import streamlit as st

RESOURCES = ["R1 Database", "R2 Report", "R3 Log file", "R4 Scan queue"]
MODES = {
    "No protection (deadlock can happen)": "none",
    "Prevention: every thread asks in the same order (R1 before R2 ...)": "order",
    "Recovery: a thread gives up after 2 s, releases and tries again": "timeout",
}


class DeadlockSim:
    """Runs one thread per plan. Each thread locks its resources one by one."""

    def __init__(self, plans, mode, hold=0.5, give_up=2.0):
        self.plans, self.mode, self.hold, self.give_up = plans, mode, hold, give_up
        self.guard = threading.Lock()                     # protects the shared state below
        self.locks = {r: threading.Lock() for r in RESOURCES}
        self.holder = {}                                  # resource -> thread holding it
        self.waiting = {}                                 # thread -> resource it waits for
        self.status = {t: "ready" for t in plans}
        self.abort = set()
        self.log = []
        self.t0 = time.perf_counter()
        self.threads = [threading.Thread(target=self._run, args=(t,), daemon=True)
                        for t in plans]

    def start(self):
        for th in self.threads:
            th.start()

    def _note(self, t, msg):
        self.log.append({"Time (s)": round(time.perf_counter() - self.t0, 2),
                         "Thread": t, "Event": msg})

    def _release_all(self, held):
        for r in reversed(held):
            with self.guard:
                self.holder.pop(r, None)
            self.locks[r].release()
        held.clear()

    def _run(self, t):
        order = list(self.plans[t])
        if self.mode == "order":                          # prevention: one global order
            order.sort(key=RESOURCES.index)
        backoff = 0.4 * (list(self.plans).index(t) + 1)   # different wait per thread
        while True:
            held, restart = [], False
            for r in order:
                with self.guard:
                    self.waiting[t] = r
                    self.status[t] = f"waiting for {r}"
                    self._note(t, f"requests {r}")
                asked = time.perf_counter()
                while not self.locks[r].acquire(timeout=0.1):
                    if t in self.abort:                    # chosen as the victim
                        with self.guard:
                            self.waiting.pop(t, None)
                            self.status[t] = "aborted (victim)"
                            self._note(t, "aborted, releases everything it held")
                        self._release_all(held)
                        return
                    if self.mode == "timeout" and time.perf_counter() - asked > self.give_up:
                        with self.guard:
                            self.waiting.pop(t, None)
                            self.status[t] = "backing off"
                            self._note(t, f"gave up waiting for {r}, releases and retries")
                        self._release_all(held)
                        time.sleep(backoff)
                        restart = True
                        break
                if restart:
                    break
                with self.guard:
                    self.waiting.pop(t, None)
                    self.holder[r] = t
                    held.append(r)
                    self.status[t] = "holding " + ", ".join(held)
                    self._note(t, f"acquires {r}")
                time.sleep(self.hold)                     # does some work, then asks for the next
            if restart:
                continue
            with self.guard:
                self.status[t] = "working (save scan + write report)"
                self._note(t, "has everything it needs, does its work")
            time.sleep(0.3)
            self._release_all(held)
            with self.guard:
                self.status[t] = "finished"
                self._note(t, "finished and released everything")
            return

    def snapshot(self):
        with self.guard:
            return dict(self.holder), dict(self.waiting), dict(self.status), list(self.log)


def find_cycle(holder, waiting):
    """Wait-for graph: T waits for a resource held by U gives the edge T -> U.
    A cycle in this graph is a deadlock. Returns the threads in the cycle."""
    wait_for = {t: holder[r] for t, r in waiting.items() if r in holder}
    for start in wait_for:
        path, node = [], start
        while node in wait_for and node not in path:
            path.append(node)
            node = wait_for[node]
        if node in path:
            return path[path.index(node):]
    return []


def rag_dot(threads, resources, holder, waiting, cycle):
    """Resource Allocation Graph in Graphviz DOT language."""
    red, green, orange = "#d32f2f", "#2e9e5b", "#ef6c00"
    lines = ['digraph RAG {', 'rankdir=LR; bgcolor="white";',
             'node [fontname="Helvetica", fontsize=12]; edge [fontname="Helvetica", fontsize=10];']
    for t in threads:
        fill = "#fde2e2" if t in cycle else "#e7f1fb"
        lines.append(f'"{t}" [shape=circle, style=filled, fillcolor="{fill}", width=0.8];')
    for r in resources:
        lines.append(f'"{r}" [shape=box, style="rounded,filled", fillcolor="#f3f3f3"];')
    for r, t in holder.items():
        c = red if t in cycle else green
        lines.append(f'"{r}" -> "{t}" [label="held by", color="{c}", fontcolor="{c}", penwidth=2];')
    for t, r in waiting.items():
        c = red if t in cycle else orange
        lines.append(f'"{t}" -> "{r}" [label="requests", color="{c}", fontcolor="{c}", style=dashed, penwidth=2];')
    lines.append("}")
    return "\n".join(lines)


def _abort(victim):
    st.session_state["dl_sim"].abort.add(victim)


def render_deadlock():
    st.markdown("### Deadlock lab: Resource Allocation Graph")
    st.caption("Real Python threads lock real resources (the locks PyScan needs to save a scan "
               "and write a report). Choose the order each thread asks for them and watch the graph.")
    c1, c2, c3 = st.columns(3)
    n_t = c1.number_input("Threads", 2, 4, 2, key="dl_threads")
    n_r = c2.number_input("Resources", 2, 4, 2, key="dl_res")
    hold = c3.slider("Work time while holding (s)", 0.1, 2.0, 0.5, key="dl_hold")
    mode = MODES[st.radio("Mode", list(MODES), key="dl_mode")]
    res = RESOURCES[:n_r]
    st.markdown("**Order in which each thread asks for resources** (pick them in order)")
    plans, cols = {}, st.columns(n_t)
    for i in range(n_t):
        plans[f"T{i + 1}"] = cols[i].multiselect(
            f"T{i + 1}", res, default=[res[i % n_r], res[(i + 1) % n_r]], key=f"dl_plan_{i}_{n_r}")

    b1, b2 = st.columns(2)
    if b1.button("Run", type="primary", key="dl_run"):
        if any(not p for p in plans.values()):
            st.error("Every thread needs at least one resource.")
        else:
            old = st.session_state.get("dl_sim")
            if old:
                old.abort.update(old.plans)
            sim = DeadlockSim(plans, mode, hold=hold)
            st.session_state["dl_sim"] = sim
            sim.start()
    if b2.button("Reset", key="dl_reset"):
        old = st.session_state.pop("dl_sim", None)
        if old:
            old.abort.update(old.plans)

    sim = st.session_state.get("dl_sim")

    @st.fragment(run_every=0.5 if sim else None)
    def view():
        if not sim:
            st.info("Set the threads and press Run. Tip: T1 = R1 then R2, T2 = R2 then R1 "
                    "is the classic deadlock.")
            return
        holder, waiting, status, log = sim.snapshot()
        cycle = find_cycle(holder, waiting)
        used = sorted({r for p in sim.plans.values() for r in p}, key=RESOURCES.index)
        left, right = st.columns([3, 2])
        with left:
            st.graphviz_chart(rag_dot(list(sim.plans), used, holder, waiting, cycle))
            st.caption("Circle = thread, box = resource. Solid arrow = resource held by a thread. "
                       "Dashed arrow = thread requests a resource. Red = deadlock cycle.")
        with right:
            st.dataframe(pd.DataFrame({"Thread": list(status), "State": list(status.values())}),
                         hide_index=True, width="stretch")
        if cycle:
            st.error("**Deadlock detected!** Circular wait: " + " → ".join(cycle + cycle[:1])
                     + ". Every thread in the cycle waits for a resource another one holds.")
            st.table(pd.DataFrame({
                "Coffman condition": ["Mutual exclusion", "Hold and wait",
                                      "No preemption", "Circular wait"],
                "Here": ["A lock has only one owner at a time",
                         "Each thread holds one lock and waits for another",
                         "A lock cannot be taken away from its owner",
                         " → ".join(cycle + cycle[:1])],
                "Met?": ["Yes"] * 4}))
            v1, v2 = st.columns([2, 1])
            victim = v1.selectbox("Recovery: abort one thread (the victim)", cycle, key="dl_victim")
            v2.button("Abort victim", on_click=_abort, args=(victim,), key="dl_abort")
        elif all(s.startswith(("finished", "aborted")) for s in status.values()):
            st.success("All threads are done. No deadlock is left.")
        if log:
            st.dataframe(pd.DataFrame(log[::-1]), hide_index=True, width="stretch", height=220)

    view()


# ---------------- Banker's algorithm ----------------

BANK_RES = ["Threads", "Sockets", "DB connections"]
BANK_DEFAULT = pd.DataFrame({
    "Process": ["P0", "P1", "P2", "P3", "P4"],
    "Alloc Threads": [0, 2, 3, 2, 0], "Alloc Sockets": [1, 0, 0, 1, 0], "Alloc DB": [0, 0, 2, 1, 2],
    "Max Threads": [7, 3, 9, 2, 4], "Max Sockets": [5, 2, 0, 2, 3], "Max DB": [3, 2, 2, 2, 3],
})
SHORT = ["Threads", "Sockets", "DB"]


def safety(avail, alloc, need, names):
    """Banker's safety algorithm. Returns (is_safe, safe_sequence, steps)."""
    work, finish, seq, steps = list(avail), [False] * len(names), [], []
    progress = True
    while progress:
        progress = False
        for i, name in enumerate(names):
            if not finish[i] and all(need[i][j] <= work[j] for j in range(len(work))):
                after = [work[j] + alloc[i][j] for j in range(len(work))]
                steps.append({"Step": len(seq) + 1, "Process": name, "Need": str(tuple(need[i])),
                              "Work before": str(tuple(work)), "Work after it finishes": str(tuple(after))})
                work, finish[i] = after, True
                seq.append(name)
                progress = True
    return all(finish), seq, steps


def render_banker():
    st.markdown("### Banker's algorithm: deadlock avoidance")
    st.caption("Scan jobs (P0, P1 ...) need threads, sockets and database connections. Before giving "
               "resources, the OS checks that every job can still finish in some order (a safe state).")
    with st.form("bk_form"):
        st.markdown("**Step 1: edit Allocation, Max and Available, then press Submit**")
        table = st.data_editor(BANK_DEFAULT, num_rows="dynamic", hide_index=True, key="bk_table",
                               width="stretch")
        a1, a2, a3 = st.columns(3)
        avail = [a1.number_input("Available Threads", 0, 99, 3),
                 a2.number_input("Available Sockets", 0, 99, 3),
                 a3.number_input("Available DB", 0, 99, 2)]
        if st.form_submit_button("Submit", type="primary"):
            table = table.dropna().reset_index(drop=True)
            if table.empty:
                st.error("Add at least one process.")
            else:
                st.session_state["bk_res"] = (table, avail)
    res = st.session_state.get("bk_res")
    if not res:
        st.info("Press **Submit** to check whether the system is in a safe state.")
        return
    table, avail = res
    st.markdown("**Step 2: result**")
    names = [str(n) for n in table["Process"]]
    alloc = table[[f"Alloc {s}" for s in SHORT]].astype(int).values.tolist()
    mx = table[[f"Max {s}" for s in SHORT]].astype(int).values.tolist()
    need = [[mx[i][j] - alloc[i][j] for j in range(3)] for i in range(len(names))]
    if any(v < 0 for row in need for v in row):
        st.error("Allocation cannot be bigger than Max.")
        return
    st.markdown("**Need = Max − Allocation**")
    st.dataframe(pd.DataFrame(need, columns=[f"Need {s}" for s in SHORT], index=names),
                 width="stretch")

    ok, seq, steps = safety(avail, alloc, need, names)
    if ok:
        st.success("**Safe state.** Safe sequence: ⟨ " + ", ".join(seq) + " ⟩")
    else:
        st.error("**Unsafe state.** Only these can finish: " + (", ".join(seq) or "none")
                 + ". The rest could end in deadlock.")
    if steps:
        st.dataframe(pd.DataFrame(steps), hide_index=True, width="stretch")

    st.markdown("#### Try a request")
    r0, r1, r2, r3 = st.columns(4)
    who = r0.selectbox("Process", names, index=min(1, len(names) - 1), key="bk_who")
    req = [r1.number_input("Threads", 0, 99, 1, key="bk_r0"),
           r2.number_input("Sockets", 0, 99, 0, key="bk_r1"),
           r3.number_input("DB", 0, 99, 2, key="bk_r2")]
    if st.button("Request resources", key="bk_req"):
        i = names.index(who)
        if any(req[j] > need[i][j] for j in range(3)):
            st.error(f"Denied: {who} asks for more than it declared it needs {tuple(need[i])}.")
        elif any(req[j] > avail[j] for j in range(3)):
            st.warning(f"{who} must wait: only {tuple(avail)} is available right now.")
        else:
            new_avail = [avail[j] - req[j] for j in range(3)]
            new_alloc = [row[:] for row in alloc]
            new_need = [row[:] for row in need]
            new_alloc[i] = [alloc[i][j] + req[j] for j in range(3)]
            new_need[i] = [need[i][j] - req[j] for j in range(3)]
            ok2, seq2, _ = safety(new_avail, new_alloc, new_need, names)
            if ok2:
                st.success(f"Granted: after giving {tuple(req)} to {who} the system is still safe. "
                           "Safe sequence: ⟨ " + ", ".join(seq2) + " ⟩")
            else:
                st.error(f"Denied: giving {tuple(req)} to {who} would make the system unsafe, "
                         "so the OS makes it wait.")
