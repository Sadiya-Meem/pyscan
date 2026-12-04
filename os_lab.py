# os_lab.py
# The '🧪 OS Lab' tab: six classic Operating System topics, each with user input.

import streamlit as st
from lab_deadlock import render_deadlock, render_banker
from lab_process import render_process_control, render_race
from lab_sched import render_scheduling, render_producer_consumer


def render_os_lab():
    st.markdown("## 🧪 OS Lab")
    st.caption("Classic Operating System problems, shown with PyScan's own work: "
               "scan threads, database and report locks, and scan jobs.")
    tabs = st.tabs(["🔒 Deadlock", "🏦 Banker's algorithm", "🔄 Process control",
                    "🏁 Race condition", "📅 CPU scheduling", "🏭 Producer–consumer"])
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
