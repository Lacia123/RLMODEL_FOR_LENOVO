"""
启动 TensorBoard 可视化面板。
用法：
1) 查看全部 run：直接运行本文件
2) 只查看某次 run：
   - python run_tensorboard.py 20260326_190545
   - 或设置环境变量 TB_RUN=20260326_190545
"""
import os
import sys
import webbrowser
import subprocess
import time

BASE_LOG_DIR = os.path.join(os.path.dirname(__file__), "log", "tensorboard")
PORT = int(os.getenv("TB_PORT", "6006"))
RUN_NAME = sys.argv[1] if len(sys.argv) > 1 else os.getenv("TB_RUN", "").strip()

LOG_DIR = BASE_LOG_DIR
if RUN_NAME:
    LOG_DIR = os.path.join(BASE_LOG_DIR, RUN_NAME)

if not os.path.isdir(LOG_DIR):
    print(f"[ERROR] log dir not found: {LOG_DIR}")
    sys.exit(1)

print(f"TensorBoard log dir : {LOG_DIR}")
if RUN_NAME:
    print(f"TensorBoard run     : {RUN_NAME}")
print(f"TensorBoard port    : {PORT}")
print(f"URL                 : http://localhost:{PORT}")
print("Press Ctrl+C to stop.\n")

tb_exe = os.path.join(os.path.dirname(sys.executable), "Scripts", "tensorboard.exe")
if not os.path.isfile(tb_exe):
    tb_exe = "tensorboard"

proc = subprocess.Popen(
    [tb_exe,
     "--logdir", LOG_DIR,
     "--port", str(PORT),
     "--bind_all"],
    stdout=sys.stdout,
    stderr=sys.stderr,
)

time.sleep(3)
webbrowser.open(f"http://localhost:{PORT}")

try:
    proc.wait()
except KeyboardInterrupt:
    proc.terminate()
    print("\nTensorBoard stopped.")
