"""
build_report_data.py — DEPRECATED
==================================
This file has been renamed to render_reports.py.
All logic lives there. This shim exists only for backward compatibility.
"""
import sys
import subprocess

if __name__ == "__main__":
    print("build_report_data.py has been renamed to render_reports.py.")
    print("Forwarding call...\n")
    script = __file__.replace("build_report_data.py", "render_reports.py")
    sys.exit(subprocess.call([sys.executable, script] + sys.argv[1:]))
