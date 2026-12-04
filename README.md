# PyScan: Linux Network Security Auditor

A multithreaded TCP port scanner and security dashboard written in Python for Linux (tested on Kali Linux in VirtualBox).
It finds open ports, names the service and the program behind each port, rates the risk, gives a security score,
and shows the Operating System ideas behind the work: threads, processes, signals, deadlock and scheduling.

**Course:** CSE-3632 Operating System Lab, International Islamic University Chittagong (IIUC)

> ⚠️ For authorised use only. Scan only your own machine, your lab virtual machines, or your own home network.

## Features

**Scanning**
- Quick, custom range, or full (65,535 ports) TCP connect scan with 1–500 threads
- Service and version detection (banner grabbing) and known-issue checks
- Risk level, advice and a security score (0–100, grade A–F) for each target
- Change alerts: new or closed ports since the last scan
- Network discovery: finds live hosts in a network
- "Fix it": stops the process behind a risky port with SIGTERM
- Scan history saved in SQLite, CSV download and HTML security report
- Command-line version (`pyscan_cli.py`)

**Linux and OS concepts**
- Reads the kernel directly through `/proc` (`/proc/net/tcp`, `/proc/<PID>/fd`, `/proc/<PID>/stat`)
- Live thread monitor during a scan, thread benchmark, and a live port monitor with desktop alerts
- **OS Lab** tab:
  - Deadlock with a Resource Allocation Graph, cycle detection, prevention and recovery
  - Banker's algorithm (safe sequence and resource requests)
  - Process control with signals (SIGSTOP, SIGCONT, SIGTERM, SIGKILL), state diagram, process tree, zombie and orphan processes
  - Race condition vs mutex (lock)
  - CPU scheduling: FCFS, SJF, SRTF, Priority, Round Robin with Gantt charts
  - Producer–consumer with semaphores

## Run it

```bash
git clone https://github.com/Sadiya-Meem/pyscan.git
cd pyscan
python3 -m venv myenv
source myenv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

Command-line scan:

```bash
python3 pyscan_cli.py 127.0.0.1 -p 1-1024 -t 200
```

Demo services to scan (optional): `python3 demo_lab.py`

## Files

| File | Purpose |
|---|---|
| `app.py` | Streamlit dashboard (frontend) |
| `scanner.py` | Multithreaded port scanner, banner grabbing, host discovery |
| `linux_info.py` | Reads `/proc` for processes, threads and system info |
| `services.py` | Port names, risk levels, security score |
| `vulns.py` | Known-issue rules for service versions |
| `database.py` | SQLite scan history |
| `report.py` | HTML security report |
| `os_monitor.py`, `tools.py` | Thread view, benchmark, live monitor |
| `os_lab.py`, `lab_deadlock.py`, `lab_process.py`, `lab_sched.py` | OS Lab tab |
| `pyscan_cli.py` | Command-line version |
| `demo_lab.py` | Starts demo services for testing |

## Team

- Umme Sadia Meem (C231437)
- Salsabil Fardin (C231406)
- Rabeya Boshri Rabu (C241490)

Submitted to Miskatul Jannat Tuly, Lecturer, Department of CSE, IIUC.
