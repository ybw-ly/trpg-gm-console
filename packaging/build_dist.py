# -*- coding: utf-8 -*-
"""灯下跑团（lantern-table）分发安装版打包脚本（含 Codex 预置团数据）。

用法：
    C:\\py\\python.exe packaging\\build_dist.py [--version 0.31.0] [--keep-build] [--no-seed]

流程：
    白名单复制 → 跑 seed_codex_units.py 生成 41 个预置团（campaigns/ + room.sqlite）
    → 隐私/清洁检查 → 真实服务烟测（含所有预置团逐一 /openUnit + /desk 验证）
    → 绿色便携 zip → Inno Setup 编译（DiskSpanning，6GB+）→ SHA256SUMS + 分发说明

产物（默认在 <WORKSPACE>\\agentworkplace3\\deliverables\\lantern-table-v<版本>\\）：
    LanternTable-Setup-<版本>.exe      安装程序入口（必须与 Setup-*.bin 放在一起）
    Setup-*.bin                        安装包分卷（DiskSliceSize 3.2GB）
    LanternTable-<版本>-portable.zip   绿色便携版（解压即用）
    SHA256SUMS.txt                     全部产物的 SHA-256
    分发说明.md                         给分发者看的说明
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
import uuid
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # ...\lantern-table
PKG = ROOT / "packaging"

# 运行必需文件白名单（相对 ROOT）
WHITELIST = [
    "server.mjs",
    "rules.mjs",
    "qq.mjs",
    "index.html",
    "entry.html",
    "example.json",
    "play/director23.html",
    "play/screen.html",
    "play/atlas.mjs",
    "play/clock.mjs",
    "play/continuity.mjs",
    "play/engine.mjs",
    "play/rulebooks.mjs",
    "play/module-doc.mjs",
    "play/inventory.mjs",
    "play/library.mjs",
    "play/schedules.mjs",
    "play/keeper.png",
    "play/abbey.map.json",
    "coc-01/coc.js",
    "design-01/crypt.png",
    "docs/幻梦境手册.html",
    "docs/玩家速查.html",
    "docs/旧馆演练.map.json",
    "使用手册.md",
    "使用说明.md",
    "备团指南.md",
    "玩家速查.md",
    "通用模组素材清单.md",
    "通用模组素材清单.csv",
]

# 文档里写死本机路径的文案 → 安装版通用文案（只改打包副本，不动源文件）
DOC_REPLACEMENTS = [
    (
        r"启动脚本调用 C:\nodejs\node.exe。",
        r"启动脚本调用安装目录中的 runtime\node.exe（安装包已附带 Node 24 运行时）。",
    ),
    (
        "Y14 开头的批处理是排演脚本，不要拿来正式开团。",
        "安装版不含 Y14 排演脚本。",
    ),
]
DOCS_TO_PATCH = {"使用手册.md", "docs/幻梦境手册.html"}

BAT_FILES = {
    "start.bat": '@echo off\r\ncd /d "%~dp0"\r\n"runtime\\node.exe" launcher.mjs %*\r\nif errorlevel 1 pause\r\n',
    "局域网开团.bat": '@echo off\r\ncd /d "%~dp0"\r\nset "TABLE_BIND=0.0.0.0"\r\n"runtime\\node.exe" launcher.mjs %*\r\nif errorlevel 1 pause\r\n',
}

ENV_EXAMPLE = """# 灯下跑团本地配置示例。
# 需要时把本文件复制为 .env（同目录）再修改；不要把 .env 发给玩家。
# 监听所有 IPv4 网卡（局域网开团；只在可信局域网使用）：
#TABLE_BIND=0.0.0.0
# 固定端口（默认每次启动自动选择空闲端口）：
#TABLE_PORT=3780
""".replace("\n", "\r\n")

FIRST_RUN = """灯下跑团 v{version} · 首次使用

【入口】
- start.bat           统一入口：先选游玩身份（主持人 / 玩家）→ 选团 → 进入游玩界面；
                      主持人选团页右上角「＋ 新团」直接进入备团工作（新建团）。
                      默认团 = 02 宇普西龙14号疑云（已配好 41 幕），全部 {units} 个预置团都可选。
- 局域网开团.bat      同统一入口，监听所有网卡（TABLE_BIND=0.0.0.0），只在可信局域网使用。

启动后会自动打开浏览器；黑色控制台窗口请保留，关闭窗口或按 Ctrl+C 即停止服务。
同一时间只运行一个入口，换入口前先关掉已经打开的那个。

【预置团（{units} 个，Codex 复核版素材）】
母舰：02 宇普西龙14号疑云、03 孙悟空、04 箭在弦上、05 一磅肉、06 焦灼先知的使徒、
      07 死寂行星（漂流船 / 阿列克西斯号 / 卫星与殖民地 / 地表与红塔）、08 绞肉机、09 排水渠、10 神怒
匕首之心：01 黑木林信使、02 雾谷借声、03 西塔的最后一班、04 月河的逆流客
龙金之劫：4 章 26 节（患难之交 / 巨魔头骨巷 / 火球 / 龙金之季）
每个团都有：素材库（图/文档/节点图）、场景(地点+变化)、变量按节点挂载、节点地图。

【数据放在哪】
团数据保存在本目录：room.sqlite（默认团）和 campaigns\\ 文件夹（index.sqlite + 各团 *.sqlite），约 6.4 GB。
卸载不会删除它们。备份或迁移时拷贝这两处即可（先停服务再拷贝）。

【先看什么】
docs\\幻梦境手册.html  —— 离线手册（Ctrl+F 搜索 / Ctrl+P 打印）
使用手册.md           —— 主持人操作手册
玩家速查.md           —— 给玩家看的说明

【注意】
- 邀请码、主持入口、.env、主持手册不要整包发给玩家；玩家只收玩家地址和各自的邀请码。
- 自动配置的团：场景正文（玩家旁白）为空、由主持口述，触发条件在主持备注里；
  05 一磅肉的节点图是 8 个分区级节点（其 52 张地图在素材库里）；没有通路数据的团不编造路线。
- 局域网开团与安全边界见 使用手册.md 第 7 节。
- 需要固定端口时，把 .env.example 复制为 .env 并设置 TABLE_PORT。
"""


def log(msg: str) -> None:
    print(f"[build] {msg}", flush=True)


def node_version(node_exe: Path) -> str:
    out = subprocess.run([str(node_exe), "-v"], capture_output=True, text=True, timeout=20)
    return out.stdout.strip() or "unknown"


def copy_tree(stage: Path, version: str) -> None:
    missing = [rel for rel in WHITELIST if not (ROOT / rel).is_file()]
    if missing:
        raise SystemExit("白名单文件缺失：\n  " + "\n  ".join(missing))
    for rel in WHITELIST:
        src, dst = ROOT / rel, stage / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if rel in DOCS_TO_PATCH:
            text = src.read_text(encoding="utf-8")
            for old, new in DOC_REPLACEMENTS:
                if old in text:
                    text = text.replace(old, new)
            dst.write_text(text, encoding="utf-8")
        else:
            shutil.copy2(src, dst)

    # 内置 Node 运行时
    runtime = stage / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    node_src = Path(r"C:\nodejs\node.exe")
    if not node_src.is_file():
        raise SystemExit(f"找不到 Node 运行时：{node_src}")
    shutil.copy2(node_src, runtime / "node.exe")
    lic = Path(r"C:\nodejs\LICENSE")
    if lic.is_file():
        shutil.copy2(lic, runtime / "LICENSE-node.txt")

    # 启动器与脚本
    shutil.copy2(PKG / "launcher.mjs", stage / "launcher.mjs")
    for name, body in BAT_FILES.items():
        (stage / name).write_bytes(body.encode("ascii"))

    # 说明与示例
    (stage / ".env.example").write_text(ENV_EXAMPLE, encoding="utf-8")
    (stage / "首次使用.txt").write_text(FIRST_RUN.format(version=version, units=41).replace("\n", "\r\n"), encoding="utf-8-sig")
    (stage / "版本说明.txt").write_text(
        f"灯下跑团 v{version}\r\n"
        f"打包时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}\r\n"
        f"基于 lantern-table v{version} 源码打包（含打包时工作区改动）。\r\n"
        f"运行环境：Windows x64，内置 Node {node_version(node_src)}。\r\n"
        f"预置团：41 个（母舰复核版 02–10 共 12 个团、匕首之心 4 团、龙金之劫 26 节）。\r\n"
        f"默认团：02 宇普西龙14号疑云（room.sqlite）。\r\n",
        encoding="utf-8-sig",
    )
    log("已复制白名单文件、运行时、启动脚本")


def seed_units(stage: Path, build: Path) -> list[dict]:
    """调用 seed_codex_units.py 生成 campaigns/ 与 room.sqlite；返回校验报告。"""
    rep = build / "seed_report.json"
    log("开始生成 Codex 预置团（41 个，约 6.1GB，约 40s）……")
    r = subprocess.run(
        [sys.executable, str(PKG / "seed_codex_units.py"), "--out", str(stage), "--report", str(rep)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800,
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    tail = "\n".join(r.stdout.strip().splitlines()[-6:])
    if r.returncode != 0:
        print(r.stdout[-3000:])
        print(r.stderr[-2000:])
        raise SystemExit("预置团生成失败")
    log(tail)
    return json.loads(rep.read_text(encoding="utf-8"))


def privacy_check(stage: Path, allow_data: bool = True) -> None:
    bad = []
    for p in stage.rglob("*"):
        if not p.is_file():
            continue
        name = p.name.lower()
        rel = p.relative_to(stage).as_posix()
        if name == ".env" or name == "host.html" or name.endswith((".sqlite-wal", ".sqlite-shm")):
            bad.append(rel)
        if rel.startswith(("work/", "reports/", ".git/")):
            bad.append(rel)
        if name.endswith(".sqlite"):
            ok = allow_data and (rel == "room.sqlite" or (rel.startswith("campaigns/") and rel.count("/") == 1))
            if not ok:
                bad.append(rel)
        if rel.startswith("campaigns/") and not (rel.endswith(".sqlite")):
            bad.append(rel)
        if name.endswith(".bat") and p.name not in BAT_FILES:
            bad.append(rel)
        if name == "seed_report.json":
            bad.append(rel)
    # 不该出现本机路径
    for rel in ("使用手册.md", "docs/幻梦境手册.html"):
        t = (stage / rel).read_text(encoding="utf-8")
        if "C:\\nodejs" in t or "C:/nodejs" in t:
            bad.append(f"{rel} 仍含 C:\\nodejs")
        if "Y14 开头的批处理" in t:
            bad.append(f"{rel} 仍含 Y14 排演文案")
    if bad:
        raise SystemExit("隐私/清洁检查未通过：\n  " + "\n  ".join(sorted(set(bad))))
    log("隐私/清洁检查通过")


def _http_json(url: str, data: dict | None, token: str | None, timeout: float = 30):
    body = None if data is None else json.dumps(data).encode("utf-8")
    headers = {"Connection": "close"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, data=body, headers=headers, method="POST" if data is not None else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, json.loads(r.read().decode("utf-8"))


def smoke_test(stage: Path, mode: str, report: list[dict] | None, build: Path) -> None:
    """在 stage 里真起服务验证（会写入 session_log 开场行/内置素材，属正常首次打开行为）。"""
    logf_path = build / f"smoke-{mode}.log"
    node = stage / "runtime" / "node.exe"
    target = stage / ("campaigns/studio.html" if mode == "studio" else "host.html")
    if target.exists():
        target.unlink()
    with open(logf_path, "wb") as logf:
        args = [str(node), "launcher.mjs", "--no-open"] + (["--studio"] if mode == "studio" else [])
        proc = subprocess.Popen(args, cwd=str(stage), stdout=logf, stderr=subprocess.STDOUT)
        try:
            url = None
            deadline = time.time() + 40
            while time.time() < deadline:
                if proc.poll() is not None:
                    break
                if target.exists():
                    m = re.search(r'(http://127\.0\.0\.1:\d+/[^"]*)', target.read_text(encoding="utf-8"))
                    if m:
                        url = m.group(1)
                        break
                time.sleep(0.25)
            if not url:
                out = logf_path.read_text(encoding="utf-8", errors="replace")[-1500:]
                raise SystemExit(f"冒烟失败（{mode}）：未拿到入口地址\n{out}")
            base = url.split("#")[0]
            origin = re.match(r"(http://127\.0\.0\.1:\d+)/", url).group(1)
            key = url.split("#", 1)[1] if "#" in url else ""
            # 入口页
            req = urllib.request.Request(base, headers={"Connection": "close"})
            with urllib.request.urlopen(req, timeout=20) as r:
                status, body = r.status, r.read(20000)
            if status != 200 or b"html" not in body.lower():
                raise SystemExit(f"冒烟失败（{mode}）：入口页 status={status}")
            # /state
            st, state = _http_json(origin + "/state", {}, key)
            if st != 200 or state.get("error"):
                raise SystemExit(f"冒烟失败（{mode}）：/state {state}")
            if mode == "host":
                if state.get("unit") != "默认团":
                    raise SystemExit(f"冒烟失败（host）：unit={state.get('unit')}")
                # 默认团必须是预置的 02：读 /desk 看场景数
                _, desk = _http_json(origin + "/desk", {"knownRev": -1}, key)
                ns = len(desk.get("scenes", []))
                if ns < 30:
                    raise SystemExit(f"冒烟失败（host）：默认团 scenes={ns}")
                log(f"冒烟通过（host）：默认团 {state.get('unit')}，{ns} 幕")
            else:
                st, units = _http_json(origin + "/units", {}, key)
                if st != 200 or not units.get("units"):
                    raise SystemExit(f"冒烟失败（studio）：/units {units}")
                ulist = units["units"]
                expect = {r["name"]: r for r in (report or [])}
                bad = []
                for u in ulist:
                    st, op = _http_json(origin + "/openUnit", {"id": u["id"]}, key)
                    if st != 200 or not op.get("session"):
                        bad.append((u["name"], "openUnit", op))
                        continue
                    st, desk = _http_json(origin + "/desk", {"knownRev": -1}, op["session"])
                    if st != 200 or desk.get("error") or not isinstance(desk.get("scenes"), list):
                        bad.append((u["name"], "desk", desk))
                        continue
                    ns = len(desk["scenes"])
                    ex = expect.get(u["name"])
                    if ex and ns != ex["scenes"]:
                        bad.append((u["name"], f"scenes {ns}!={ex['scenes']}"))
                    if ns == 0:
                        bad.append((u["name"], "no scenes"))
                if len(ulist) != 41:
                    bad.append(("units", f"count {len(ulist)} != 41"))
                if bad:
                    raise SystemExit(f"冒烟失败（studio）：{bad[:6]}")
                log(f"冒烟通过（studio）：41 个团全部 /openUnit + /desk 加载成功")
        finally:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
            time.sleep(0.8)
            try:
                if target.exists():
                    target.unlink()
            except Exception:
                pass


def make_zip(stage: Path, zip_path: Path, version: str) -> None:
    root_name = f"LanternTable-{version}"
    files = sorted(p for p in stage.rglob("*") if p.is_file())
    log(f"打绿色版 zip（{len(files)} 个文件，约 6.4GB，约 1–3 分钟）……")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=1, allowZip64=True) as z:
        for i, p in enumerate(files):
            z.write(p, f"{root_name}/{p.relative_to(stage).as_posix()}")
            if (i + 1) % 10 == 0:
                print(f"[build]   zip {i + 1}/{len(files)}", flush=True)
    log(f"绿色版已生成：{zip_path.name}（{zip_path.stat().st_size / 1073741824:.2f} GB，{len(files)} 个文件）")


def find_iscc() -> Path:
    cands = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe",
        Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
        Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
    ]
    for c in cands:
        if c.is_file():
            return c
    raise SystemExit("未找到 Inno Setup 6 的 ISCC.exe；请先 winget install JRSoftware.InnoSetup")


def find_cn_isl() -> Path:
    cands = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "Languages" / "ChineseSimplified.isl",
        PKG / "ChineseSimplified.isl",
    ]
    for c in cands:
        if c.is_file():
            return c
    raise SystemExit("未找到 Inno Setup 简体中文语言包 ChineseSimplified.isl")


def compile_installer(build: Path, stage: Path, out_dir: Path, version: str) -> list[Path]:
    iscc = find_iscc()
    isl_src = find_cn_isl()
    isl = build / "ChineseSimplified.isl"
    isl.write_text(isl_src.read_text(encoding="utf-8-sig"), encoding="utf-8-sig")

    tmpl = (PKG / "installer.iss.tmpl").read_text(encoding="utf-8")
    app_id = "{{" + str(uuid.uuid5(uuid.NAMESPACE_URL, "lantern-table/desktop-installer")).upper() + "}"
    v4 = ".".join((version.split(".") + ["0", "0", "0"])[:4])
    subs = {
        "@@VERSION@@": version,
        "@@VERSION4@@": v4,
        "@@APPID@@": app_id,
        "@@OUTPUTDIR@@": str(out_dir),
        "@@STAGEDIR@@": str(stage),
        "@@ISL@@": str(isl),
    }
    iss_text = tmpl
    for k, v in subs.items():
        iss_text = iss_text.replace(k, v)
    iss = build / "LanternTable.iss"
    iss.write_text(iss_text, encoding="utf-8-sig")

    log(f"编译安装程序（DiskSpanning，无压缩，约 6.5GB，约 1–3 分钟）……")
    r = subprocess.run([str(iscc), str(iss)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3600)
    base = f"LanternTable-Setup-{version}"
    out_exe = out_dir / f"{base}.exe"
    if r.returncode != 0 or not out_exe.is_file():
        print(r.stdout[-3000:])
        print(r.stderr[-2000:])
        raise SystemExit("Inno Setup 编译失败")
    produced = [out_exe] + sorted(out_dir.glob(f"{base}*.bin")) + sorted(out_dir.glob("Setup-*.bin"))
    produced = sorted(set(produced), key=lambda p: p.name)
    for p in produced:
        log(f"  安装产物：{p.name}（{p.stat().st_size / 1073741824:.2f} GB）")
    return produced


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(4 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_docs(out_dir: Path, version: str, install_files: list[Path], zip_path: Path, report: list[dict]) -> None:
    exe = next((p for p in install_files if p.suffix.lower() == ".exe"), install_files[0])
    bins = [p for p in install_files if p != exe]
    total_mb = sum(r["mb"] for r in report)
    mounted = [r for r in report if r["dropped_objs"]]
    drop_note = ""
    if mounted:
        drop_note = "（05 一磅肉按分区挂变量的场景较多，每幕最多 20 个变量，超出部分保留在素材库，未挂载合计 %d 项）" % sum(r["dropped_objs"] for r in report)
    table = "\n".join(
        f"| {r['name']} | {r['scenes']} | {r['assets']} | {r['nodes']} | {r['mb']:.0f} MB |"
        for r in report
    )
    readme = f"""# 灯下跑团 v{version} · 分发包说明（含 Codex 预置团）

## 产物

| 文件 | 用途 |
| --- | --- |
| `{exe.name}` | 安装程序入口（**必须**与下面的 .bin 分卷放在同一目录） |
{chr(10).join(f"| `{p.name}` | 安装包分卷（{p.stat().st_size / 1073741824:.2f} GB） |" for p in bins)}
| `{zip_path.name}` | 绿色便携版（约 6.4GB，解压到任意可写目录双击 `start.bat`） |
| `SHA256SUMS.txt` | 校验值 |

> 安装包用 Inno Setup 磁盘分卷（单文件上限 4.2GB，数据约 6.3GB）。复制分发时要带上 exe + 所有 `Setup-*.bin`。

## 安装版做了什么

- 装到 `%LOCALAPPDATA%\\Programs\\LanternTable`（用户级，无需管理员；安装后约 6.4GB）。
- 开始菜单：灯下跑团（统一入口：选身份→选团→游玩/＋新团备团）/ 灯下跑团 · 局域网开团 / 使用手册（离线）/ 卸载；桌面快捷方式可选。
- 卸载**不删除**团数据（`room.sqlite`、`campaigns\\*.sqlite`）。
- 内含 Node 24 运行时（`runtime\\node.exe`），目标机器不需要安装 Node。
- 安装程序未做代码签名，首次运行若弹「Windows 已保护你的电脑」，点「更多信息 → 仍要运行」。

## 预置团（41 个，素材来自 Codex 复核版）

- **默认团** = `02 宇普西龙14号疑云`（`room.sqlite`，与试演团同源：41 幕手写旁白 + 16 节点 + 66 件素材 + 文档）。
- 统一入口「主持人 → 选团」里可选全部 41 个团（点击进入游玩界面；「＋ 新团」进入备团工作）：

| 团 | 场景数 | 素材数 | 节点数 | 库大小 |
| --- | --- | --- | --- | --- |
{table}

合计素材库约 {total_mb:.0f} MB。来源：`<WORKSPACE>\\agentworkplace1\\TRPG-1214\\母舰复核版-1215`（02–10 共 11 个团）、`匕首之心01/02`（4 团）、`DND长战役\\01 龙金之劫`（26 节）。

### 自动配置口径

- 素材：清单里全部图片进素材库（类别：地点/变化→背景，人物/特殊个体→立绘，物品/装置/载具→物品，手卡/线索→线索，地图→地图，特效→特效）；各团的主持文档、带团稿、手卡原文、节点 JSON 也进素材库。
- 场景：地点 + 变化各成一幕，`title = 编号 标题`，底图 = 对应素材；触发条件（condition/page）写入**主持备注**（note）。
- 场景正文（text）：除 02 默认团外**留空**，由主持照原文口述，避免把主持触发条件漏给玩家。
- 变量：按清单 node / 变量表 挂到同节点场景，位置取清单 `position`；每幕最多 20 个（引擎上限），`portable`、`手卡` 标记保留。{drop_note}
- 节点图：优先用各模块 `主持/节点/*.json`（多张可合并）；没有可匹配数据的用清单节点自动生成（不编造 edges）。**05 一磅肉** 的节点图按《分区视角.csv》做成 8 个分区节点（它还有 52 张地图在素材库里）。**07 漂流船**清单节点代号与节点 JSON 对不上，自动生成了 34 个节点（无通路）。
- 07DG 私人梦境与搜寻（仅 1 页 HTML/CSV，无 manifest）未做成团。

## 本机注意

`<WORKSPACE>\\agentworkplace3` 目录带 Low 完整性标签，Inno Setup 6.7 会拒绝从该目录下启动安装程序（静默退出 1、无日志）。
打包脚本会把产物目录设为 Medium；手工复制到其它低标签目录时请先复制到桌面或 D 盘，或执行
`icacls <目录> /setintegritylevel "(OI)(CI)Medium"`。

## 重新打包

```
C:\\py\\python.exe <WORKSPACE>\\agentworkplace3\\lantern-table\\packaging\\build_dist.py --version {version}
```

脚本：`packaging/build_dist.py`（主流程）+ `packaging/seed_codex_units.py`（Codex 素材 → 预置团）。
只重生成预置团可单独跑：`C:\\py\\python.exe packaging\\seed_codex_units.py --out <stage目录>`。
"""
    (out_dir / "分发说明.md").write_text(readme, encoding="utf-8")
    lines = []
    for p in install_files + [zip_path]:
        lines.append(f"{sha256(p)}  {p.name}")
    (out_dir / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    log("已写分发说明与 SHA256SUMS.txt")


def clean_old(out_dir: Path) -> None:
    if not out_dir.is_dir():
        return
    for p in out_dir.iterdir():
        if p.is_dir():
            if p.name.startswith("_build"):
                shutil.rmtree(p, ignore_errors=True)
            continue
        if p.name.startswith(("LanternTable-Setup-", "Setup-", "LanternTable-0.", "LanternTable-1.")) or p.name in ("SHA256SUMS.txt", "分发说明.md", "seed_report.json"):
            try:
                p.unlink()
            except Exception as e:
                log(f"清理旧产物失败 {p.name}: {e}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default="0.31.0")
    ap.add_argument("--keep-build", action="store_true")
    ap.add_argument("--skip-test", action="store_true")
    ap.add_argument("--no-seed", action="store_true")
    args = ap.parse_args()
    version = args.version

    out_dir = ROOT.parent / "deliverables" / f"lantern-table-v{version}"
    out_dir.mkdir(parents=True, exist_ok=True)
    ensure_runnable_integrity(out_dir)
    clean_old(out_dir)
    build = out_dir / f"_build-{int(time.time())}"
    stage = build / f"LanternTable-{version}"
    stage.mkdir(parents=True, exist_ok=True)

    log(f"版本 {version} → {out_dir}")
    copy_tree(stage, version)
    report: list[dict] = []
    if not args.no_seed:
        report = seed_units(stage, build)
    privacy_check(stage)

    if not args.skip_test:
        smoke_test(stage, "host", report, build)
        smoke_test(stage, "studio", report, build)
        privacy_check(stage)

    zip_path = out_dir / f"LanternTable-{version}-portable.zip"
    make_zip(stage, zip_path, version)
    install_files = compile_installer(build, stage, out_dir, version)
    write_docs(out_dir, version, install_files, zip_path, report)

    if not args.keep_build:
        shutil.rmtree(build, ignore_errors=True)
    log("完成。")


def ensure_runnable_integrity(p: Path) -> None:
    """Inno Setup 6.7 拒绝从 Low 完整性标签目录运行；把产物目录设为 Medium。"""
    try:
        r = subprocess.run(
            ["icacls", str(p), "/setintegritylevel", "(OI)(CI)Medium"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
        )
        if r.returncode == 0:
            log(f"已将 {p.name} 完整性标签设为 Medium")
        else:
            log("警告：icacls 设置 Medium 标签失败（安装包从该目录启动可能被 Inno Setup 拒绝）")
    except Exception as e:
        log(f"警告：icacls 设置标签失败：{e}")


if __name__ == "__main__":
    main()
