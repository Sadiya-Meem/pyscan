# services.py
# Port information: service name, risk level and security advice.

PORT_INFO = {
    21:    ("FTP", "High", "Sends passwords in plain text. Use SFTP instead, or close this port."),
    22:    ("SSH", "Medium", "Secure, but a common brute-force target. Use key login and disable root login."),
    23:    ("Telnet", "High", "No encryption at all. Close it and use SSH instead."),
    25:    ("SMTP", "Medium", "Mail server. Make sure it is not an open relay that anyone can use."),
    53:    ("DNS", "Medium", "Should only answer your own network, or it can be abused in attacks."),
    80:    ("HTTP", "Medium", "Web traffic is not encrypted. Use HTTPS (port 443) instead."),
    110:   ("POP3", "High", "Email passwords sent in plain text. Use POP3S (port 995)."),
    139:   ("NetBIOS", "High", "Old Windows file sharing, often attacked. Close it if not needed."),
    143:   ("IMAP", "Medium", "Unencrypted email. Use IMAPS (port 993)."),
    443:   ("HTTPS", "Low", "Encrypted web traffic. Keep the server software updated."),
    445:   ("SMB", "High", "File sharing used by many worms (e.g. WannaCry). Never expose it to the internet."),
    2323:  ("Telnet (alternate)", "High", "Telnet on another port, a favourite target of IoT malware. Close it."),
    3306:  ("MySQL", "High", "A database should not be reachable from outside. Allow local access only."),
    3389:  ("RDP", "High", "Remote desktop, heavily attacked. Use a VPN and strong passwords."),
    5432:  ("PostgreSQL", "High", "A database should not be reachable from outside. Allow local access only."),
    5900:  ("VNC", "High", "Remote screen sharing, often with weak passwords. Restrict or close it."),
    6379:  ("Redis", "High", "Often runs with no password. Bind it to 127.0.0.1 only."),
    8000:  ("HTTP (test server)", "Medium", "Development server. Stop it when you are not using it."),
    8080:  ("HTTP (alternate)", "Medium", "Often a test or proxy server. Close it if not needed."),
    8501:  ("Streamlit", "Low", "This is PyScan itself running."),
    27017: ("MongoDB", "High", "Many databases were leaked because this port was open. Enable login and bind locally."),
}

# Used by the quick scan.
COMMON_PORTS = PORT_INFO

RISK_ICON = {"High": "🔴 High", "Medium": "🟠 Medium", "Low": "🟢 Low"}
RISK_PENALTY = {"High": 25, "Medium": 10, "Low": 2}


def get_service(port):
    """Return the common service name for a port, or 'Unknown'."""
    return PORT_INFO.get(port, ("Unknown",))[0]


def get_risk(port):
    """Return (risk level, advice) for a port."""
    if port in PORT_INFO:
        return PORT_INFO[port][1], PORT_INFO[port][2]
    return "Medium", "Unknown service. Check the process column to see which program opened it."


def security_score(risks):
    """Start from 100 and subtract points for every open port.

    Returns (score, grade). risks is a list like ["High", "Low", ...].
    """
    score = max(0, 100 - sum(RISK_PENALTY[r] for r in risks))
    for limit, grade in [(90, "A"), (75, "B"), (60, "C"), (40, "D")]:
        if score >= limit:
            return score, grade
    return score, "F"
