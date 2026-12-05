# os_lab.py
# The 'OS Lab' tab: nine classic Operating System topics, each with user input.

import streamlit as st
from lab_deadlock import render_deadlock, render_banker
from lab_process import render_process_control, render_race
from lab_sched import render_scheduling, render_producer_consumer
from lab_memory import render_paging, render_disk, render_alloc


def render_os_lab():
    st.markdown("## OS Lab")
    st.caption("Classic Operating System problems, shown with PyScan's own work: "
               "scan threads, database and report locks, and scan jobs. "
               "Every lab takes your own input. Open 'What is this?' in a lab for a short explanation.")
    tabs = st.tabs(["Deadlock", "Banker's algorithm", "Process control",
                    "Race condition", "CPU scheduling", "Producer–consumer",
                    "Page replacement", "Disk scheduling", "Memory allocation"])
    with tabs[0]:
        render_deadlock()
    with tabs[1]:
        render_banker()
    with tabs[2]:
        render_process_control()
    with tabs[3]:
        render_race()
    with tabs[4]:
        render_scheduling()
    with tabs[5]:
        render_producer_consumer()
    with tabs[6]:
        render_paging()
    with tabs[7]:
        render_disk()
    with tabs[8]:
        render_alloc()
