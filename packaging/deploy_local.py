"""把已打好的版本推送到本机安装目录（默认 <DRIVE>\\LanternTable），保留团数据。

用法：
    C:\\py\\python.exe packaging\\deploy_local.py --version 0.25.11
    C:\\py\\python.exe packaging\\deploy_local.py --version 0.25.11 --dir <DRIVE>\\LanternTable --restart

说明：
- 仅覆盖程序文件（白名单 / 文档 / 启动脚本 / runtime），不触碰 `room.sqlite`、`campaigns\\`、`.env`。
- 覆盖前把被替换的旧程序文件备份到 `<dir>-programs-backup-<旧版本>-<时间>`。
- 只做文件部署与校验；`--restart` 时用 PowerShell 结束旧进程并重新启动 start.bat。
"""
from pathlib import Path
import argparse, json, re, shutil, subprocess, sys, time, zipfile

sys.stdout.reconfigure(encoding='utf-8')
ROOT = Path(__file__).resolve().parents[1]
DELIV = ROOT.parent / 'deliverables'


def installed_version(inst: Path) -> str:
    p = inst / 'play' / 'director23.html'
    if not p.is_file():
        return 'unknown'
    m = re.search(r"(\d+\.\d+\.\d+)\s+已连接", p.read_text(encoding='utf-8'))
    return m.group(1) if m else 'unknown'


def stop_installed(inst: Path) -> None:
    ps = (
        "Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -like '" + str(inst) + "*' -or $_.CommandLine -like '*" + str(inst) + "*' }"
        " | Where-Object { $_.Name -in @('node.exe','cmd.exe') } | ForEach-Object { & taskkill.exe /PID $_.ProcessId /T /F | Out-Null }"
    )
    subprocess.run(['powershell', '-NoProfile', '-Command', ps], capture_output=True, text=True, timeout=60)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--version', required=True)
    ap.add_argument('--dir', default=r'<DRIVE>\LanternTable')
    ap.add_argument('--zip', default='')
    ap.add_argument('--restart', action='store_true')
    ap.add_argument('--no-backup', action='store_true')
    ap.add_argument('--force', action='store_true')
    args = ap.parse_args()

    ver = args.version
    inst = Path(args.dir)
    zpath = Path(args.zip) if args.zip else DELIV / f'lantern-table-v{ver}' / f'LanternTable-{ver}-portable.zip'
    if not zpath.is_file():
        raise SystemExit(f'找不到便携包：{zpath}')
    if not inst.is_dir():
        raise SystemExit(f'安装目录不存在：{inst}')

    oldver = installed_version(inst)
    print(f'已安装版本：{oldver} → 目标版本：{ver}（目录 {inst}）')
    z = zipfile.ZipFile(zpath)
    prefix = f'LanternTable-{ver}/'
    prog = [(i.filename[len(prefix):], i) for i in z.infolist()
            if i.filename.startswith(prefix) and not i.filename.endswith('/')
            and i.filename[len(prefix):] != 'room.sqlite'
            and not i.filename[len(prefix):].startswith('campaigns/')]
    need = args.force or oldver != ver
    if not need:
        for rel, i in prog:
            f = inst / rel
            if not f.is_file() or f.stat().st_size != i.file_size:
                need = True
                break
    if not need:
        print('已是最新版本且程序文件一致，跳过覆盖。')
    else:
        stop_installed(inst)
        time.sleep(0.8)
        if not args.no_backup:
            backup = inst.parent / f'{inst.name}-programs-backup-{oldver}-{time.strftime("%Y%m%d-%H%M%S")}'
            backup.mkdir(parents=True, exist_ok=True)
            n = 0
            for p in inst.rglob('*'):
                if not p.is_file():
                    continue
                rel = p.relative_to(inst)
                top = rel.parts[0]
                if top in ('campaigns', 'room.sqlite') or (len(rel.parts) == 1 and p.name.startswith('unins')):
                    continue
                if top == 'runtime' and p.name != 'LICENSE-node.txt':
                    continue
                dst = backup / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, dst)
                n += 1
            print(f'旧程序文件已备份到：{backup}（{n} 个文件）')

        copied = 0
        for rel, i in prog:
            out = inst / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(z.read(i))
            copied += 1
        skipped = len(z.namelist()) - len(prog)
        print(f'已停止旧进程，复制程序文件 {copied} 个（跳过团数据/目录项 {skipped} 个）')

    inst_ver = installed_version(inst)
    if inst_ver != ver:
        raise SystemExit(f'部署后版本校验失败：dir={inst_ver}, expect={ver}')
    print(f'版本校验通过：{inst / "play" / "director23.html"} = {inst_ver}')
    if (inst / 'room.sqlite').exists():
        print(f'团数据保留：room.sqlite { (inst / "room.sqlite").stat().st_size } 字节，campaigns 目录未改动')

    if args.restart:
        stop_installed(inst)
        time.sleep(1)
        subprocess.Popen(['cmd.exe', '/c', str(inst / 'start.bat')], cwd=str(inst), creationflags=subprocess.CREATE_NEW_CONSOLE)
        print('已重新启动 start.bat（浏览器会自动打开新版入口）。')
    else:
        print('旧服务已停止；需要时请重新双击桌面快捷方式或 start.bat 启动。')


if __name__ == '__main__':
    main()
