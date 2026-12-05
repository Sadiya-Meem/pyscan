# lab_memory.py
# OS Lab part 4: memory and disk management.
#   - Page replacement: FIFO, LRU, Optimal
#   - Disk scheduling: FCFS, SSTF, SCAN, C-SCAN, LOOK, C-LOOK
#   - Memory allocation: First fit, Best fit, Worst fit, Next fit

import altair as alt
import pandas as pd
import streamlit as st

HIT, FAULT = "#c8e6c9", "#ffcdd2"          # light green / light red cells


def parse_numbers(text):
    """'7, 0 1  2' -> [7, 0, 1, 2]. Returns None if something is not a number."""
    try:
        return [int(x) for x in text.replace(",", " ").split()]
    except ValueError:
        return None


# ======================= Page replacement =======================

def page_replace(refs, frames, algo):
    """Return one step per page request: (page, frames after, 'Hit'/'Fault', page removed)."""
    mem, steps, last_used, queue = [], [], {}, []
    for i, page in enumerate(refs):
        removed = None
        if page in mem:
            result = "Hit"
        else:
            result = "Fault"
            if len(mem) < frames:
                mem.append(page)
                queue.append(page)
            else:
                if algo == "FIFO":                       # oldest page goes out
                    victim = queue.pop(0)
                elif algo == "LRU":                      # page not used for the longest time
                    victim = min(mem, key=lambda p: last_used[p])
                else:                                    # Optimal: page used furthest in future
                    future = refs[i + 1:]
                    victim = max(mem, key=lambda p: future.index(p) if p in future else 10 ** 9)
                mem[mem.index(victim)] = page
                if algo == "FIFO":
                    queue.append(page)
                removed = victim
        last_used[page] = i
        steps.append((page, list(mem), result, removed))
    return steps


def step_table(steps, frames):
    cols = {}
    for i, (page, mem, result, removed) in enumerate(steps):
        cells = [str(mem[f]) if f < len(mem) else "" for f in range(frames)]
        cols[f"{i + 1}: {page}"] = cells + ["Hit" if result == "Hit" else "Miss", "" if removed is None else str(removed)]
    index = [f"Frame {f + 1}" for f in range(frames)] + ["Hit / Miss", "Removed"]
    return pd.DataFrame(cols, index=index)


def colour_columns(df):
    """Green column for a hit, red column for a fault."""
    def col_style(col):
        colour = HIT if col.iloc[-2] == "Hit" else FAULT
        return [f"background-color: {colour}; color: black"] * len(col)
    return df.style.apply(col_style, axis=0)


def render_paging():
    st.markdown("### Page replacement")
    with st.expander("What is this? (read first)", expanded=False):
        st.markdown(
            "RAM has only a few **frames** (slots). A program asks for **pages** one by one. "
            "If the page is already in RAM it is a **hit**; if not, it is a **miss (page fault)** and "
            "the OS must load it, removing an old page when RAM is full.\n\n"
            "- **FIFO**: remove the page that came in first (like a queue).\n"
            "- **LRU**: remove the page not used for the longest time.\n"
            "- **Optimal**: remove the page that will not be needed for the longest time "
            "(best possible, but needs to know the future).\n\n"
            "*Real-life example:* a desk with room for 3 books. When a 4th book is needed, "
            "which book goes back to the shelf?")

    with st.form("pg_form"):
        st.markdown("**Step 1: enter your input, then press Submit**")
        c1, c2 = st.columns([3, 1])
        text = c1.text_input("Page reference string (numbers separated by spaces)",
                             "7 0 1 2 0 3 0 4 2 3 0 3 2 1 2 0 1 7 0 1")
        frames = c2.number_input("Number of frames", 1, 10, 3)
        algos = st.multiselect("Algorithms", ["FIFO", "LRU", "Optimal"],
                               default=["FIFO", "LRU", "Optimal"])
        if st.form_submit_button("Submit", type="primary"):
            refs = parse_numbers(text)
            if not refs or not algos:
                st.error("Write the pages as whole numbers separated by spaces, "
                         "and choose at least one algorithm.")
            else:
                st.session_state["pg_res"] = (refs[:40], int(frames), algos)
                if len(refs) > 40:
                    st.warning("Only the first 40 pages are used.")
    res = st.session_state.get("pg_res")
    if not res:
        st.info("Enter a page string and press **Submit** to see the result.")
        return
    refs, frames, algos = res

    st.markdown(f"**Step 2: result** for {len(refs)} pages and {frames} frames")
    results = {a: page_replace(refs, frames, a) for a in algos}
    rows = []
    for a, steps in results.items():
        hits = sum(s[2] == "Hit" for s in steps)
        rows.append({"Algorithm": a, "Hits": hits, "Misses (page faults)": len(refs) - hits,
                     "Hit ratio": f"{hits / len(refs):.0%}",
                     "Miss ratio": f"{(len(refs) - hits) / len(refs):.0%}"})
    summary = pd.DataFrame(rows)

    for col, row in zip(st.columns(len(rows)), rows):
        with col.container(border=True):
            st.markdown(f"#### {row['Algorithm']}")
            h, m = st.columns(2)
            h.metric("Hits", row["Hits"])
            m.metric("Misses", row["Misses (page faults)"])
            st.caption(f"Hit ratio {row['Hit ratio']} · Miss ratio {row['Miss ratio']}")
    best = summary.loc[summary["Misses (page faults)"].idxmin(), "Algorithm"]
    st.success(f"Fewest misses: **{best}**")

    left, right = st.columns([1.3, 1])
    with left:
        st.dataframe(summary, hide_index=True, width="stretch")
    with right:
        long = summary.melt(id_vars="Algorithm", value_vars=["Hits", "Misses (page faults)"],
                            var_name="Result", value_name="Count")
        st.altair_chart(alt.Chart(long).mark_bar().encode(
            x=alt.X("Algorithm:N", sort=None, axis=alt.Axis(labelAngle=0)),
            y=alt.Y("Count:Q", stack=True),
            color=alt.Color("Result:N", scale=alt.Scale(domain=["Hits", "Misses (page faults)"],
                                                        range=["#2e9e5b", "#d32f2f"])),
            tooltip=["Algorithm", "Result", "Count"]).properties(height=220), width="stretch")

    pick = st.radio("Show the step-by-step table for", list(results), horizontal=True, key="pg_pick")
    st.caption("Each column is one page request. green = hit (page already in RAM), "
               "red = miss (page fault). 'Removed' shows which page was taken out.")
    st.dataframe(colour_columns(step_table(results[pick], frames)), width="stretch")

    with st.expander("Misses vs number of frames (Belady's anomaly check)"):
        rows = [{"Frames": f, "Algorithm": a,
                 "Misses": sum(s[2] == "Fault" for s in page_replace(refs, f, a))}
                for f in range(1, 8) for a in ["FIFO", "LRU", "Optimal"]]
        df = pd.DataFrame(rows)
        st.altair_chart(alt.Chart(df).mark_line(point=True).encode(
            x="Frames:O", y="Misses:Q", color="Algorithm:N",
            tooltip=["Algorithm", "Frames", "Misses"]).properties(height=260), width="stretch")
        fifo = df[df["Algorithm"] == "FIFO"]["Misses"].tolist()
        bad = [f + 2 for f in range(len(fifo) - 1) if fifo[f + 1] > fifo[f]]
        if bad:
            st.warning(f"Belady's anomaly found: FIFO has MORE misses with {bad[0]} frames than "
                       f"with {bad[0] - 1}.")
        else:
            st.info("No Belady's anomaly here: more frames never gave more misses. "
                    "Try the string 1 2 3 4 1 2 5 1 2 3 4 5 to see FIFO get worse with 4 frames than 3.")


# ======================= Disk scheduling =======================

def disk_schedule(requests, head, size, algo, towards_high):
    """Return the list of cylinders the head visits, starting at the head."""
    path, pending, pos = [head], list(requests), head
    low = sorted(r for r in pending if r < pos)
    high = sorted(r for r in pending if r >= pos)
    if algo == "FCFS":
        path += pending
    elif algo == "SSTF":
        while pending:
            nxt = min(pending, key=lambda r: (abs(r - pos), r))
            pending.remove(nxt)
            path.append(nxt)
            pos = nxt
    elif algo in ("SCAN", "LOOK"):
        if towards_high:
            path += high
            if low:
                if algo == "SCAN":
                    path.append(size - 1)              # go to the end of the disk
                path += low[::-1]
        else:
            path += low[::-1]
            if high:
                if algo == "SCAN":
                    path.append(0)
                path += high
    else:                                              # C-SCAN, C-LOOK: one direction only
        if towards_high:
            path += high
            if low:
                if algo == "C-SCAN":
                    path += [size - 1, 0]               # to the end, jump back to the start
                path += low
        else:
            path += low[::-1]
            if high:
                if algo == "C-SCAN":
                    path += [0, size - 1]
                path += high[::-1]
    clean = [path[0]]
    for p in path[1:]:
        if p != clean[-1]:
            clean.append(p)
    return clean


def render_disk():
    st.markdown("### Disk scheduling")
    with st.expander("What is this? (read first)", expanded=False):
        st.markdown(
            "A hard disk has a **head** that moves across **cylinders** (tracks) to read data. "
            "Many programs ask for data at different cylinders. The order in which the OS serves them "
            "changes how far the head must move. Less movement = faster disk.\n\n"
            "- **FCFS**: serve in the order the requests came.\n"
            "- **SSTF**: always go to the closest request next.\n"
            "- **SCAN** (elevator): move to one end serving requests, then turn back.\n"
            "- **C-SCAN**: move to one end, jump back to the start, serve in one direction only.\n"
            "- **LOOK / C-LOOK**: like SCAN / C-SCAN but turn at the last request, not the disk end.\n\n"
            "*Real-life example:* a lift in a building. It does not go floor 2 → 9 → 3 → 8; "
            "it goes up serving everyone on the way, then comes down.")

    all_algos = ["FCFS", "SSTF", "SCAN", "C-SCAN", "LOOK", "C-LOOK"]
    with st.form("dk_form"):
        st.markdown("**Step 1: enter your input, then press Submit**")
        c1, c2, c3 = st.columns([3, 1, 1])
        text = c1.text_input("Request queue (cylinder numbers)", "98 183 37 122 14 124 65 67")
        head = c2.number_input("Head starts at", 0, 9999, 53)
        size = c3.number_input("Disk size (cylinders)", 10, 10000, 200)
        c4, c5 = st.columns([1, 2])
        towards_high = c4.radio("Head is moving towards",
                                ["Lower cylinders", "Higher cylinders"]) == "Higher cylinders"
        algos = c5.multiselect("Algorithms", all_algos, default=all_algos)
        if st.form_submit_button("Submit", type="primary"):
            reqs = parse_numbers(text)
            if not reqs or not algos:
                st.error("Write the cylinders as numbers separated by spaces, and choose an algorithm.")
            elif head >= size or max(reqs) >= size or min(reqs) < 0:
                st.error(f"Every cylinder and the head must be between 0 and {int(size) - 1}.")
            else:
                st.session_state["dk_res"] = (reqs, int(head), int(size), towards_high, algos)
    res = st.session_state.get("dk_res")
    if not res:
        st.info("Enter the request queue and press **Submit** to see the result.")
        return
    reqs, head, size, towards_high, algos = res

    st.markdown(f"**Step 2: result** for {len(reqs)} requests, head at {head}, moving "
                f"{'up' if towards_high else 'down'}")
    paths = {a: disk_schedule(reqs, head, size, a, towards_high) for a in algos}
    summary = pd.DataFrame([{
        "Algorithm": a, "Total head movement": sum(abs(p[i + 1] - p[i]) for i in range(len(p) - 1)),
        "Average per request": round(sum(abs(p[i + 1] - p[i]) for i in range(len(p) - 1)) / len(reqs), 1),
        "Order served": " → ".join(map(str, p))} for a, p in paths.items()])
    for col, (_, row) in zip(st.columns(len(summary)), summary.iterrows()):
        col.metric(row["Algorithm"], row["Total head movement"], "cylinders", delta_color="off")
    best = summary.loc[summary["Total head movement"].idxmin(), "Algorithm"]
    st.success(f"Least head movement: **{best}** ({summary['Total head movement'].min()} cylinders)")
    st.dataframe(summary, hide_index=True, width="stretch",
                 column_config={"Order served": st.column_config.TextColumn(width="large")})
    st.caption("C-SCAN counts the jump back to the start as movement too.")

    pick = st.radio("Draw the head movement for", algos, horizontal=True, key="dk_pick")
    p = paths[pick]
    df = pd.DataFrame({"Step": range(len(p)), "Cylinder": p})
    line = alt.Chart(df).mark_line(point=alt.OverlayMarkDef(size=70)).encode(
        x=alt.X("Cylinder:Q", scale=alt.Scale(domain=[0, size - 1]), axis=alt.Axis(orient="top")),
        y=alt.Y("Step:O", title="Order"), tooltip=["Step", "Cylinder"])
    labels = alt.Chart(df).mark_text(dx=14, dy=-8).encode(x="Cylinder:Q", y="Step:O", text="Cylinder:Q")
    st.altair_chart((line + labels).properties(height=40 * len(p) + 40), width="stretch")


# ======================= Memory allocation =======================

def allocate(blocks, procs, strategy, variable):
    """Return (rows per process, free space left in each block, used pieces per block)."""
    free = list(blocks)
    pieces = [[] for _ in blocks]                       # (process, size) inside each block
    taken = [False] * len(blocks)
    rows, last = [], 0
    for pi, size in enumerate(procs):
        ok = [i for i in range(len(blocks)) if free[i] >= size and (variable or not taken[i])]
        choice = None
        if ok:
            if strategy == "First fit":
                choice = ok[0]
            elif strategy == "Best fit":
                choice = min(ok, key=lambda i: (free[i], i))
            elif strategy == "Worst fit":
                choice = max(ok, key=lambda i: (free[i], -i))
            else:                                        # Next fit: continue from the last block used
                order = list(range(last, len(blocks))) + list(range(0, last))
                choice = next(i for i in order if i in ok)
        name = f"P{pi + 1}"
        if choice is None:
            rows.append({"Process": name, "Size (KB)": size, "Block": "Not allocated (waits)",
                         "Block size (KB)": "-", "Left in block (KB)": "-"})
            continue
        free[choice] -= size
        taken[choice] = True
        last = choice
        pieces[choice].append((name, size))
        rows.append({"Process": name, "Size (KB)": size, "Block": f"Block {choice + 1}",
                     "Block size (KB)": str(blocks[choice]), "Left in block (KB)": str(free[choice])})
    return rows, free, pieces


def render_alloc():
    st.markdown("### Memory allocation")
    with st.expander("What is this? (read first)", expanded=False):
        st.markdown(
            "Free memory is split into **blocks** (holes) of different sizes. Each new **process** "
            "needs a block big enough for it. The OS must choose which block to use.\n\n"
            "- **First fit**: the first block that is big enough.\n"
            "- **Best fit**: the smallest block that is big enough (least waste).\n"
            "- **Worst fit**: the biggest block (leaves a large hole for later).\n"
            "- **Next fit**: like first fit, but continues from where it stopped last time.\n\n"
            "**Fixed partitions**: one process per block, the rest of the block is wasted "
            "(*internal fragmentation*). **Variable partitions**: the leftover space can hold "
            "another process; free space split into small useless holes is *external fragmentation*.\n\n"
            "*Real-life example:* parking cars of different sizes in parking spaces of different sizes.")
    with st.form("ma_form"):
        st.markdown("**Step 1: enter your input, then press Submit**")
        c1, c2 = st.columns(2)
        btext = c1.text_input("Memory blocks (KB)", "100 500 200 300 600")
        ptext = c2.text_input("Process sizes (KB), in arrival order", "212 417 112 426")
        c3, c4 = st.columns([2, 1])
        strategy = c3.radio("Strategy", ["First fit", "Best fit", "Worst fit", "Next fit"],
                            horizontal=True)
        variable = c4.radio("Partition type", ["Variable", "Fixed"], horizontal=True) == "Variable"
        if st.form_submit_button("Submit", type="primary"):
            blocks, procs = parse_numbers(btext), parse_numbers(ptext)
            if not blocks or not procs or min(blocks + procs) <= 0:
                st.error("Write the sizes as positive whole numbers separated by spaces.")
            else:
                st.session_state["ma_res"] = (blocks, procs, strategy, variable)
    res = st.session_state.get("ma_res")
    if not res:
        st.info("Enter the memory blocks and processes and press **Submit** to see the result.")
        return
    blocks, procs, strategy, variable = res
    st.markdown(f"**Step 2: result** with **{strategy}**, "
                f"{'variable' if variable else 'fixed'} partitions")

    rows, free, pieces = allocate(blocks, procs, strategy, variable)
    placed = sum(r["Block"] != "Not allocated (waits)" for r in rows)
    used = sum(s for blk in pieces for _, s in blk)
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Processes placed", f"{placed} / {len(procs)}")
    m2.metric("Memory used", f"{used} KB")
    m3.metric("Memory utilisation", f"{used / sum(blocks):.0%}")
    if variable:
        m4.metric("Free space left", f"{sum(free)} KB", "external fragmentation", delta_color="off")
    else:
        waste = sum(free[i] for i in range(len(blocks)) if pieces[i])
        m4.metric("Wasted inside blocks", f"{waste} KB", "internal fragmentation", delta_color="off")
    waiting = [r["Process"] for r in rows if r["Block"].startswith("Not")]
    if waiting:
        st.warning(f"{', '.join(waiting)} could not be placed, even though "
                   f"{sum(free)} KB is free in total. The free space is split into small pieces.")

    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

    # Picture of memory: one bar per block, coloured pieces = processes, grey = free
    bars = []
    for i, blk in enumerate(pieces):
        start = 0
        for name, size in blk:
            bars.append({"Block": f"Block {i + 1} ({blocks[i]} KB)", "Part": name, "Start": start,
                         "End": start + size, "Size": size})
            start += size
        if blocks[i] - start > 0:
            bars.append({"Block": f"Block {i + 1} ({blocks[i]} KB)", "Part": "Free", "Start": start,
                         "End": blocks[i], "Size": blocks[i] - start})
    df = pd.DataFrame(bars)
    names = [f"P{i + 1}" for i in range(len(procs))] + ["Free"]
    palette = ["#4e79a7", "#f28e2b", "#59a14f", "#e15759", "#76b7b2", "#edc948", "#b07aa1",
               "#ff9da7", "#9c755f"]
    colours = [palette[i % len(palette)] for i in range(len(procs))] + ["#d0d0d0"]
    order = [f"Block {i + 1} ({blocks[i]} KB)" for i in range(len(blocks))]
    chart = alt.Chart(df).mark_bar(stroke="white", strokeWidth=1).encode(
        x=alt.X("Start:Q", title="KB"), x2="End:Q", y=alt.Y("Block:N", sort=order, title=None),
        color=alt.Color("Part:N", scale=alt.Scale(domain=names, range=colours), title=""),
        tooltip=["Block", "Part", "Size"])
    text = alt.Chart(df[df["Part"] != "Free"]).mark_text(color="white", fontWeight="bold").encode(
        x="mid:Q", y=alt.Y("Block:N", sort=order), text="Part:N"
    ).transform_calculate(mid="(datum.Start + datum.End) / 2")
    st.markdown("#### Memory map")
    st.altair_chart((chart + text).properties(height=45 * len(blocks) + 30), width="stretch")

    with st.expander("Compare all four strategies"):
        comp = []
        for s in ["First fit", "Best fit", "Worst fit", "Next fit"]:
            r, f, pc = allocate(blocks, procs, s, variable)
            u = sum(sz for blk in pc for _, sz in blk)
            comp.append({"Strategy": s,
                         "Placed": sum(x["Block"] != "Not allocated (waits)" for x in r),
                         "Not placed": sum(x["Block"] == "Not allocated (waits)" for x in r),
                         "Utilisation": f"{u / sum(blocks):.0%}"})
        st.dataframe(pd.DataFrame(comp), hide_index=True, width="stretch")
