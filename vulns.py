# vulns.py
# Checks service banners against a small offline list of known problems.
# (A real tool would ask a live vulnerability database such as the NVD.)

import re

# (pattern to look for in the banner, severity, what is wrong and what to do)
RULES = [
    (r"vsftpd 2\.3\.4", "Critical",
     "vsftpd 2.3.4 contains a known backdoor (CVE-2011-2523). Replace it now."),
    (r"OpenSSH[_ ](8\.[5-9]|9\.[0-7])(?!\d)", "High",
     "OpenSSH 8.5 to 9.7 is affected by 'regreSSHion' (CVE-2024-6387). Update OpenSSH."),
    (r"Tomcat/9\.0\.([0-9]|[12][0-9]|30)\b", "High",
     "Tomcat 9.0.30 and older is affected by 'Ghostcat' (CVE-2020-1938). Update to 9.0.31+."),
    (r"redis_version:6\.0\.([0-9]|1[0-5])\b", "High",
     "Redis 6.0 before 6.0.16 has known memory bugs (e.g. CVE-2021-32626). Update Redis."),
    (r"^5\.7\.|MySQL.*\b5\.7\.", "Medium",
     "MySQL 5.7 reached end of life in October 2023 and gets no security fixes. Upgrade."),
    (r"Ubuntu 18\.04", "Medium",
     "Ubuntu 18.04 standard support ended in May 2023. Upgrade the operating system."),
    (r"no password|authentication disabled", "High",
     "The service has no password / login switched off. Anyone who reaches it gets full access."),
    (r"SimpleHTTP", "Low",
     "Python's http.server is a test server, not meant for real use."),
]


def check_banner(banner):
    """Return a list of (severity, message) for every rule that matches."""
    return [(sev, msg) for pattern, sev, msg in RULES
            if banner and re.search(pattern, banner, re.IGNORECASE)]
