"""一键回归：依次运行 P2 团务台、语音/头像/遮挡层、限速切幕三个隔离测试。

用法：C:\\py\\python.exe tests\\run_all.py
"""
from pathlib import Path
import os, subprocess, sys, time

sys.stdout.reconfigure(encoding='utf-8')
root = Path(__file__).resolve().parent
tests = ['entry.py', 'p2_console.py', 'voice_avatar_layers.py', 'slow_scene.py']
env = {**os.environ, 'PYTHONIOENCODING': 'utf-8'}
results = []
for name in tests:
    t0 = time.time()
    print(f'=== {name} ===', flush=True)
    r = subprocess.run([sys.executable, '-I', str(root / name)], cwd=str(root.parent), env=env,
                       capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=600)
    tail = '\n'.join((r.stdout or '').strip().splitlines()[-4:])
    print(tail, flush=True)
    ok = r.returncode == 0 and ('ALL ENTRY TESTS PASS' in r.stdout or 'ALL P2 TESTS PASS' in r.stdout or 'ALL FEATURE TESTS PASS' in r.stdout or 'PASS late response discarded' in r.stdout)
    results.append((name, ok, round(time.time() - t0, 1)))
    if not ok and r.stderr:
        print(r.stderr[-800:], flush=True)
print('=== summary ===')
for name, ok, sec in results:
    print(f'{"PASS" if ok else "FAIL"}  {name}  {sec}s')
sys.exit(0 if all(ok for _, ok, _ in results) else 1)
