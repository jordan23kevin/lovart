import subprocess, sys
from datetime import datetime

log_path = r'E:\Hermes\项目\Lovart\lovart_run.log'
log_file = open(log_path, 'a', encoding='utf-8', buffering=1)
log_file.write(f"\n{'='*60}\n{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} — 启动\n{'='*60}\n")
log_file.flush()

p = subprocess.Popen(
    [sys.executable, '-u', 'run_fixed.py'],
    stdout=log_file, stderr=subprocess.STDOUT,
    cwd=r'E:\Hermes\项目\Lovart'
)
try:
    p.wait()
finally:
    log_file.write(f"\n{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} — 退出 (code={p.returncode})\n")
    log_file.close()
