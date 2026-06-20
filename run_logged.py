import subprocess, sys, os
log = open(r'E:\Hermes\项目\Lovart\lo_output.log', 'w', buffering=1)
p = subprocess.Popen(
    [sys.executable, '-u', 'run_fixed.py'],
    stdout=log, stderr=subprocess.STDOUT,
    cwd=r'E:\Hermes\项目\Lovart'
)
try:
    p.wait()
except KeyboardInterrupt:
    p.kill()
