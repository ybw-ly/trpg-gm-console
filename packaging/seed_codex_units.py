# -*- coding: utf-8 -*-
"""把 Codex 做的跑团素材（母舰复核版 02–10、匕首之心 01–04、龙金之劫 26 节）
配置成 lantern-table 的预置团：写入 <stage>/campaigns/*.sqlite + index.sqlite，
并把 02 宇普西龙14号疑云 作为默认团写入 <stage>/room.sqlite。

用法：
    C:\\py\\python.exe packaging\\seed_codex_units.py --out <stage目录> [--only 关键字,...]

数据来源（默认）：
    <WORKSPACE>\\agentworkplace1\\TRPG-1214\\母舰复核版-1215
    <WORKSPACE>\\agentworkplace1\\TRPG-1214\\匕首之心01 / 匕首之心02
    <WORKSPACE>\\agentworkplace1\\TRPG-1214\\DND长战役\\01 龙金之劫

原则：
- 素材/文档全部进该团 assets 表（BLOB），同团内按 sha256 去重；
- 场景 = 清单里 kind 为 地点/变化 的条目；变量（人物/特殊个体/物品/装置/载具/手卡/特效/线索）
  按 node（母舰 02–10 的节点 id；匕首/龙金之劫的节点名）挂到同节点场景；每幕最多 20 个；
- 节点图优先用各模块 主持/节点/*.json（选覆盖场景节点最多的，含「初始」优先），
  没有的模块自动生成；无通路数据时 edges 留空（不编造路线）；
- 02 宇普西龙14号疑云 直接用已排演过的 seed_y14.mjs 生成（含 41 幕手写旁白/备注）。
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

DATA = Path(r"<WORKSPACE>\agentworkplace1\TRPG-1214")
ROOT = Path(__file__).resolve().parent.parent          # ...\lantern-table
MOM = DATA / "母舰复核版-1215"
DH_DIRS = [DATA / "匕首之心01", DATA / "匕首之心02"]
DND_BASE = DATA / "DND长战役" / "01 龙金之劫"
NODE = Path(r"C:\nodejs\node.exe")

NS = uuid.UUID("6f1d3f1e-6a52-4c0f-9e4e-0f6b9c4d7a21")

SCENE_KINDS = {"地点", "变化", "环境空景", "场景差分", "过渡场景", "补充视角", "结局与余波", "封面与开场"}
VAR_KINDS = {"人物", "特殊个体", "角色差分", "生物与异常", "物品", "物品图", "装置", "装置与载具", "载具", "手卡", "线索手卡", "线索", "特效", "特效层"}
KIND_MAP = {
    "地点": "背景", "变化": "背景", "环境空景": "背景", "场景差分": "背景", "过渡场景": "背景",
    "补充视角": "背景", "结局与余波": "背景", "封面与开场": "背景",
    "人物": "立绘", "人物立绘": "立绘", "特殊个体": "立绘", "生物与异常": "立绘", "角色差分": "立绘",
    "物品": "物品", "物品图": "物品", "装置": "物品", "装置与载具": "物品", "载具": "物品",
    "手卡": "线索", "线索手卡": "线索", "线索": "线索",
    "地图": "地图", "特效": "特效", "特效层": "特效",
}
MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp",
        ".txt": "text/plain", ".md": "text/plain", ".json": "application/json"}
OBJ_DEFAULT_POS = {
    "立绘": (50, 53, 82), "物品": (50, 69, 32), "线索": (50, 50, 82), "特效": (50, 50, 100),
}
PRIORITY = {"立绘": 0, "物品": 1, "特效": 2, "线索": 3}
MAX_OBJ = 20


def log(msg: str) -> None:
    print(f"[seed] {msg}", flush=True)


def truthy(v) -> bool:
    if isinstance(v, bool):
        return v
    return str(v).strip().lower() in ("true", "1", "yes", "y", "是")


def clean_name(s: str) -> str:
    return re.sub(r"^\d+\s*", "", s.strip()).strip()


def resolve_file(mod_dir: Path, rel: str) -> Path | None:
    rel = (rel or "").replace("\\", "/").strip()
    if not rel:
        return None
    name = Path(rel).name
    cands = [mod_dir / rel, mod_dir / "主持" / rel, mod_dir / "主持" / "素材" / name,
             mod_dir / "主持" / "地图" / name, mod_dir / "主持" / name, mod_dir / "玩家" / name]
    for c in cands:
        if c.is_file():
            return c
    return None


def parse_pos(pos, kind: str):
    dx, dy, dh = OBJ_DEFAULT_POS.get(kind, (50, 60, 60))
    if not pos or not str(pos).strip():
        return dx, dy, dh
    s = str(pos).strip()
    x, y, h = dx, dy, dh
    if re.search(r"[/,，]", s):
        parts = re.split(r"[/,，]", s)[:3]
        vals = []
        for p in parts:
            m = re.search(r"\d+(?:\.\d+)?", p)
            vals.append(float(m.group()) if m else None)
        if len(vals) > 0 and vals[0] is not None:
            x = vals[0]
        if len(vals) > 1 and vals[1] is not None:
            y = vals[1]
        if len(vals) > 2 and vals[2] is not None:
            h = vals[2]
    x = max(0, min(100, int(round(x))))
    y = max(0, min(100, int(round(y))))
    h = max(5, min(100, int(round(h))))
    return x, y, h


def node_tokens(raw) -> list[str]:
    if raw is None:
        return []
    return [t.strip() for t in re.split(r"[/、,，;；|｜]", str(raw)) if t.strip()]


def build_thumbs(conn: sqlite3.Connection, min_bytes: int = 80 * 1024, max_side: int = 360) -> int:
    """为大于 80KB 的图片素材生成 WebP 缩略图存入 thumbs 表；无 Pillow 时静默跳过。"""
    try:
        from PIL import Image
        import io
    except Exception:
        return 0
    conn.execute("CREATE TABLE IF NOT EXISTS thumbs(id TEXT PRIMARY KEY,body BLOB)")
    have = {r[0] for r in conn.execute("SELECT id FROM thumbs")}
    rows = conn.execute(
        "SELECT id,mime,body FROM assets WHERE mime LIKE 'image/%' AND body IS NOT NULL AND length(body)>=?",
        (min_bytes,)).fetchall()
    n = 0
    for aid, mime, body in rows:
        if aid in have or not body:
            continue
        try:
            im = Image.open(io.BytesIO(body))
            try:
                im.seek(0)
            except Exception:
                pass
            im = im.convert("RGBA")
            if max(im.size) > max_side:
                im.thumbnail((max_side, max_side), Image.LANCZOS)
            bg = Image.new("RGB", im.size, (14, 24, 28))
            bg.paste(im, mask=im.split()[3])
            bio = io.BytesIO()
            bg.save(bio, "WEBP", quality=72, method=4)
            t = bio.getvalue()
            if len(t) >= len(body) * 0.95:
                continue
            conn.execute("INSERT OR REPLACE INTO thumbs VALUES(?,?)", (aid, t))
            n += 1
        except Exception:
            continue
    return n


class DB:
    def __init__(self, path: Path):
        if path.exists():
            path.unlink()
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.conn = sqlite3.connect(str(path))
        self.conn.execute("PRAGMA journal_mode=OFF")
        self.conn.execute("PRAGMA synchronous=OFF")
        self.conn.execute("PRAGMA temp_store=MEMORY")
        self.conn.execute("CREATE TABLE store(id TEXT PRIMARY KEY, doc TEXT NOT NULL)")
        self.conn.execute("CREATE TABLE assets(id TEXT PRIMARY KEY,name TEXT,kind TEXT,mime TEXT,bytes INTEGER,tags TEXT,archived INTEGER,digest TEXT UNIQUE,body BLOB)")
        self.digests: dict[str, str] = {}
        self.dropped = 0

    def store(self, key: str, doc) -> None:
        self.conn.execute("INSERT OR REPLACE INTO store VALUES(?,?)", (key, json.dumps(doc, ensure_ascii=False)))

    def put_blob(self, data: bytes, name: str, kind: str, tags: str, mime: str) -> str:
        import hashlib
        digest = hashlib.sha256(data).hexdigest()
        if digest in self.digests:
            return self.digests[digest]
        aid = str(uuid.uuid4())
        self.conn.execute(
            "INSERT INTO assets VALUES(?,?,?,?,?,?,0,?,?)",
            (aid, name[:140], kind, mime, len(data), tags[:160], digest, data),
        )
        self.digests[digest] = aid
        return aid

    def put_file(self, path: Path, name: str, kind: str, tags: str) -> str:
        mime = MIME.get(path.suffix.lower(), "application/octet-stream")
        return self.put_blob(path.read_bytes(), name, kind, tags, mime)

    def commit(self) -> None:
        self.conn.commit()

    def close(self) -> None:
        try:
            build_thumbs(self.conn)
        except Exception:
            pass
        self.conn.commit()
        self.conn.close()


def _scene_tokens(manifest: list[dict]) -> list[set[str]]:
    out = []
    for e in manifest:
        if e.get("kind") in SCENE_KINDS:
            toks = set(node_tokens(e.get("node")))
            if toks:
                out.append(toks)
    return out


def _coverage(tok_sets: list[set[str]], ids: set[str], names: set[str]) -> int:
    all_keys = ids | names
    return sum(1 for t in tok_sets if t & all_keys)


def select_node_map(mod_dir: Path, manifest: list[dict], unit_name: str,
                    partitions: list[str] | None = None, is_05: bool = False):
    """返回 (map_dict, 来源说明)。"""
    scene_nodes = [str(e.get("node")).strip() for e in manifest if e.get("kind") in SCENE_KINDS and str(e.get("node") or "").strip()]
    tok_sets = _scene_tokens(manifest)

    # 05 一磅肉没有节点 JSON，但场景节点前缀 0..7 就是 8 个分区（分区视角.csv）
    if is_05 and partitions:
        nodes = []
        cols = 4
        for i, pname in enumerate(partitions[:8]):
            c, r = i % cols, i // cols
            nodes.append({"id": f"P{i}", "name": pname[:12],
                          "x": 80 + c * 150, "y": 100 + r * 120})
        m = {"title": "一磅肉 · 八个分区"[:40], "nodes": nodes, "edges": [],
             "current": "P0", "known": ["P0"], "trail": ["P0"]}
        return m, f"按 分区视角.csv 自动生成 {len(nodes)} 个分区节点（无通路）"

    cands = []
    ndir = mod_dir / "主持" / "节点"
    if ndir.is_dir():
        cands = sorted(ndir.glob("*.json"))
    loaded = []
    for f in cands:
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(d, dict) or not isinstance(d.get("nodes"), list):
            continue
        ids = {str(n.get("id")) for n in d["nodes"] if isinstance(n, dict) and n.get("id") is not None}
        names = {str(n.get("name")) for n in d["nodes"] if isinstance(n, dict) and n.get("name") is not None}
        covered = _coverage(tok_sets, ids, names)
        loaded.append(dict(file=f, d=d, covered=covered))
    loaded_sorted = sorted(loaded, key=lambda x: (x["covered"], 1 if "初始" in x["file"].name else 0, -len(x["d"]["nodes"])), reverse=True)
    best = loaded_sorted[0] if loaded_sorted else None
    best_map = sanitize_map(best["d"], unit_name) if best and best["covered"] > 0 else None

    # 多个节点图（分层/多区域示意图）合并：id 不冲突且不超过 100 个节点时取覆盖更高的
    if len(loaded) > 1:
        order = sorted(loaded, key=lambda x: (1 if "初始" in x["file"].name else 0), reverse=True)
        ids, nodes, edges = set(), [], []
        current = ""
        for item in order:
            d = item["d"]
            if not current and d.get("current"):
                current = str(d.get("current"))
            for n in d["nodes"]:
                if not isinstance(n, dict):
                    continue
                nid = str(n.get("id") or "").strip()
                if nid and nid not in ids and len(nodes) < 100:
                    ids.add(nid)
                    nodes.append(dict(n, id=nid))
            for e in (d.get("edges") or []):
                if isinstance(e, (list, tuple)) and len(e) == 2:
                    a, b = str(e[0]), str(e[1])
                    if a in ids and b in ids and a != b and [a, b] not in edges:
                        edges.append([a, b])
        if nodes:
            merged = {"title": (best["d"].get("title") if best else None) or unit_name,
                      "nodes": nodes, "edges": edges, "current": current,
                      "known": [current], "trail": [current]}
            mmap = sanitize_map(merged, unit_name)
            ids_set = {str(n["id"]) for n in nodes}
            names_set = {str(n.get("name")) for n in nodes}
            mcov = _coverage(tok_sets, ids_set, names_set)
            if mmap and mcov > (best["covered"] if best else 0):
                return mmap, f"合并 {len(loaded)} 个节点图（覆盖 {mcov}/{len(tok_sets)} 场景节点）"
    if best_map:
        return best_map, f"{best['file'].name}（覆盖 {best['covered']}/{len(tok_sets)} 场景节点）"

    # 没有可用节点 JSON：从场景节点自动生成（>100 个节点时退回单节点占位图）
    if not scene_nodes:
        return {"title": unit_name[:40], "nodes": [{"id": "start", "name": "入口", "x": 320, "y": 180}],
                "edges": [], "current": "start", "known": ["start"], "trail": ["start"]}, "无场景节点，单节点占位"
    uniq = []
    for n in scene_nodes:
        if n not in uniq:
            uniq.append(n)
    if len(uniq) > 100:
        return {"title": unit_name[:40], "nodes": [{"id": "start", "name": "入口", "x": 320, "y": 180}],
                "edges": [], "current": "start", "known": ["start"], "trail": ["start"]}, f"场景节点 {len(uniq)} 个超过 100，单节点占位"
    # 每个节点名取首个场景标题
    first_title = {}
    for e in manifest:
        if e.get("kind") in SCENE_KINDS:
            n = str(e.get("node") or "").strip()
            if n and n not in first_title:
                first_title[n] = clean_name(str(e.get("title") or n))[:12] or n[:12]
    nodes = []
    n = len(uniq)
    cols = max(1, math.ceil(math.sqrt(n * 1.6)))
    rows = max(1, math.ceil(n / cols))
    for i, nid in enumerate(uniq):
        c, r = i % cols, i // cols
        x = 60 + round(c * (520 / max(cols - 1, 1))) if cols > 1 else 320
        y = 60 + round(r * (260 / max(rows - 1, 1))) if rows > 1 else 180
        nodes.append({"id": str(nid)[:36], "name": str(first_title.get(nid) or nid)[:12],
                      "x": max(32, min(608, x)), "y": max(28, min(344, y))})
    m = {"title": unit_name[:40], "nodes": nodes, "edges": [], "current": nodes[0]["id"],
         "known": [nodes[0]["id"]], "trail": [nodes[0]["id"]]}
    return m, f"自动生成 {len(nodes)} 节点（无通路）"


def sanitize_map(d: dict, unit_name: str):
    nodes_in = d.get("nodes") or []
    if not isinstance(nodes_in, list) or not nodes_in:
        return None
    nodes, ids = [], set()
    for n in nodes_in[:100]:
        if not isinstance(n, dict):
            continue
        nid = str(n.get("id") or "").strip()[:36]
        if not nid or nid in ids:
            continue
        name = str(n.get("name") or nid).strip()[:12] or nid[:12]
        try:
            x = int(round(float(n.get("x", 100))))
            y = int(round(float(n.get("y", 100))))
        except Exception:
            x, y = 100, 100
        x = max(32, min(608, x))
        y = max(28, min(344, y))
        nodes.append({"id": nid, "name": name, "x": x, "y": y})
        ids.add(nid)
    if not nodes:
        return None
    edges = []
    for e in (d.get("edges") or [])[:250]:
        if isinstance(e, (list, tuple)) and len(e) == 2:
            a, b = str(e[0]), str(e[1])
            if a in ids and b in ids and a != b and [a, b] not in edges:
                edges.append([a, b])
    cur = str(d.get("current") or "")
    if cur not in ids:
        cur = nodes[0]["id"]
    known = [str(x) for x in (d.get("known") or []) if str(x) in ids]
    if cur not in known:
        known.append(cur)
    known = [cur]  # 全新开局只认识起点
    title = str(d.get("title") or unit_name).strip()[:40] or unit_name[:40]
    return {"title": title, "nodes": nodes, "edges": edges, "current": cur, "known": known, "trail": [cur]}


def collect_docs(mod_dir: Path):
    out = []
    d = mod_dir / "主持"
    if d.is_dir():
        for p in sorted(d.iterdir()):
            if p.is_file() and p.suffix.lower() in (".txt", ".md"):
                out.append((p, "手册"))
            elif p.is_file() and p.name == "结局.json":
                out.append((p, "手册"))
        hs = d / "手卡原文"
        if hs.is_dir():
            for p in sorted(hs.iterdir()):
                if p.is_file() and p.suffix.lower() == ".txt":
                    out.append((p, "手册"))
    return out


COND_KEYS = ("when", "hideWhen", "keep", "layer", "reach")


def load_cond_meta(mod_dir: Path, datatype: str, manifest: list[dict]) -> dict:
    """id → {when, hideWhen, keep, layer, reach}（发现条件链）。"""
    meta: dict[str, dict] = {}
    vp = mod_dir / "主持" / "变量表.csv"
    if datatype == "mosh" and vp.is_file():
        try:
            with open(vp, encoding="utf-8-sig", newline="") as f:
                for row in csv.DictReader(f):
                    i = (row.get("唯一编号") or "").strip()
                    if not i:
                        continue
                    meta[i] = {
                        "when": (row.get("触发") or "").strip(),
                        "hideWhen": (row.get("撤下") or "").strip(),
                        "keep": (row.get("保持") or "").strip(),
                        "layer": (row.get("层次") or "").strip(),
                        "reach": (row.get("显示对象") or "").strip(),
                    }
        except Exception:
            pass
    for e in manifest:
        i = str(e.get("id") or "")
        m = meta.get(i) or {}
        meta[i] = {
            "when": m.get("when") or str(e.get("condition") or "").strip(),
            "hideWhen": m.get("hideWhen") or "",
            "keep": m.get("keep") or str(e.get("保持") or "").strip(),
            "layer": m.get("layer") or str(e.get("顺序") or e.get("叠放") or "").strip(),
            "reach": m.get("reach") or str(e.get("受众") or "").strip(),
        }
    return meta


def attach_cond(o: dict, cond_meta: dict, vid: str) -> None:
    cm = cond_meta.get(str(vid)) or {}
    for k in COND_KEYS:
        val = str(cm.get(k) or "").strip()
        if val:
            o[k] = val[:160]


GENERIC_COND = re.compile(
    r"^(到达或切换机位|旧稿见模组说明|到达后展示|按通路进入|随场撤下|手动切换|已进入|待展示)")


def _para_after(lines: list[str], i: int, limit: int = 300) -> str:
    """取标题行之后的一段正文（遇到空行截止）。"""
    out: list[str] = []
    j = i + 1
    while j < len(lines) and lines[j].strip() and len(" ".join(out)) < limit:
        out.append(lines[j].strip())
        j += 1
    return " ".join(out)[:limit]


def build_events(mod_dir: Path) -> list[dict]:
    """从 事件索引.txt / 模组说明 / 带团稿.md / manifest 场景条件 抽模组事件列表。"""
    ev: list[dict] = []

    def add(kind: str, title: str, when: str, text: str, src: str = "") -> None:
        if len(ev) >= 40:
            return
        title = (title or "").strip()[:60]
        text = (text or "").strip()[:400]
        when = (when or "").strip()[:60]
        if not title and not text:
            return
        if any(x["title"] == title and x["text"] == text for x in ev):
            return
        ev.append({"id": f"EV-{len(ev) + 1}", "kind": kind, "title": title or text[:20], "when": when, "text": text, "done": False, "src": (src or "")[:20]})

    h = mod_dir / "主持"
    idx = h / "事件索引.txt"
    if idx.is_file():
        for line in idx.read_text(encoding="utf-8-sig", errors="replace").splitlines():
            line = line.strip()
            if not line:
                continue
            if "｜" in line:
                l, r = line.split("｜", 1)
            elif "|" in line:
                l, r = line.split("|", 1)
            else:
                l, r = line[:20], line
            kind = "natural" if re.search(r"(每[一三四五六七八九十\d]+.{0,4}(分钟|小时)|每\s*\d|计时|周期|到时|定期)", r) else "trigger"
            add(kind, l, "", r, "事件索引")
    md = h / "模组说明.txt"
    if md.is_file():
        lines = md.read_text(encoding="utf-8-sig", errors="replace").splitlines()
        for i, line in enumerate(lines):
            if "计时" in line and ("遭遇" in line or len(line.strip()) <= 12):
                j = i + 1
                while j < len(lines) and lines[j].strip():
                    txt = lines[j].strip()
                    if not re.match(r"^\d+\s", txt):  # 跳过 1 麦克 2 乔万尼 这类掷骰对应表
                        add("natural", "计时与遭遇", "", txt, "模组说明")
                    j += 1
                break
    tg = h / "带团稿.md"
    if tg.is_file():
        cur = None
        for line in tg.read_text(encoding="utf-8-sig", errors="replace").splitlines():
            if line.startswith("## "):
                if cur:
                    add(*cur, "带团稿")
                head = line[3:].strip()
                parts = [x.strip() for x in re.split(r"\s*[·•]\s*", head) if x.strip()]
                title = parts[0] if parts else head
                when = " · ".join(parts[1:]) if len(parts) > 1 else ""
                kind = "natural" if re.search(r"(分钟|小时|轮)", when) else "trigger"
                cur = [kind, title, when, ""]
            elif cur is not None:
                s = line.strip()
                if s and len(cur[3]) < 400:
                    cur[3] = (cur[3] + " " + s).strip()[:400]
        if cur:
            add(*cur, "带团稿")
    if md.is_file():
        lines = md.read_text(encoding="utf-8-sig", errors="replace").splitlines()
        # 插曲（原创插曲《名》 · 约 N 分钟 / 可分三次，每次一分钟）
        for i, line in enumerate(lines):
            m = re.search(r"插曲\s*[《「]([^》」]+)[》」](?:\s*[·•]\s*(.*))?", line)
            if m:
                dur = (m.group(2) or "").strip()
                add("natural", "插曲《" + m.group(1).strip() + "》", dur or "插曲", _para_after(lines, i), "插曲")
        # 未干预时的剧情日历（按日编号的条目，可能一行多条）
        for i, line in enumerate(lines):
            if "剧情日历" not in line:
                continue
            blob: list[str] = []
            j = i + 1
            while j < len(lines) and lines[j].strip() and not re.search(r"^(结局|停驻|收束|第\d+页)", lines[j].strip()):
                blob.append(lines[j].strip())
                j += 1
            for part in re.split(r"(?:^|(?<=。))\s*(?=\d{1,2}\s)", " ".join(blob)):
                m = re.match(r"^(\d{1,2})\s+(.+)$", part.strip())
                if m:
                    add("natural", m.group(1) + "日 · " + m.group(2)[:52], "第" + m.group(1) + "日", m.group(2), "剧情日历")
        # 可能来电表项 / 收束分支
        for line in lines:
            s = line.strip()
            m = re.match(r"^表\s*(\d+)[　\s]+(.+)$", s)
            if m:
                body = m.group(2).strip()
                kind = "natural" if re.search(r"每(逢)?整点|每(小时|分钟|轮)", body) else "trigger"
                add(kind, body[:52], "表 " + m.group(1), body, "来电表")
                continue
            m = re.match(r"^(收束[一二三四五六七八九十\d]+)[　\s]+(.+)$", s)
            if m:
                add("trigger", m.group(1), "", m.group(2), "收束")
    # 兜底：没有专门事件文档的团（DND 小节等），用 manifest 里有意义的场景触发条件
    if len(ev) < 3:
        mf = h / "manifest.json"
        if mf.is_file():
            try:
                manifest = json.loads(mf.read_text(encoding="utf-8"))
                if isinstance(manifest, dict):
                    manifest = list(manifest.values())
                seen: set[str] = set()
                for e in manifest:
                    if e.get("kind") not in ("地点", "变化"):
                        continue
                    cond = str(e.get("condition") or "").strip()
                    title = str(e.get("title") or "").strip()
                    if not title or not cond or GENERIC_COND.search(cond) or cond in seen:
                        continue
                    seen.add(cond)
                    add("trigger", title, cond, "条件「" + cond + "」触发后放映「" + title + "」", "场景条件")
            except Exception:
                pass
    return ev


def augment_02_db(dest: Path, mod_dir: Path) -> None:
    """seed_y14 生成的 02 团：补变量条件字段 + 事件列表。"""
    manifest = json.loads((mod_dir / "主持" / "manifest.json").read_text(encoding="utf-8"))
    if isinstance(manifest, dict):
        manifest = list(manifest.values())
    meta = load_cond_meta(mod_dir, "mosh", manifest)
    title2meta = {}
    for e in manifest:
        title2meta.setdefault(str(e.get("title") or "").strip(), meta.get(str(e.get("id")), {}))
    conn = sqlite3.connect(str(dest))
    th = json.loads(conn.execute("SELECT doc FROM store WHERE id='theatre'").fetchone()[0])
    n = 0
    for sc in th.get("scenes", []):
        for o in sc.get("objects", []):
            if o.get("kind") == "avatar":
                continue
            cm = title2meta.get(str(o.get("name") or "").strip())
            if not cm:
                continue
            for k in COND_KEYS:
                val = str(cm.get(k) or "").strip()
                if val:
                    o[k] = val[:160]
            n += 1
    conn.execute("INSERT OR REPLACE INTO store VALUES('theatre',?)", (json.dumps(th, ensure_ascii=False),))
    ev = build_events(mod_dir)
    conn.execute("INSERT OR REPLACE INTO store VALUES('events-list',?)", (json.dumps({"items": ev, "revision": 1}, ensure_ascii=False),))
    try:
        build_thumbs(conn)
    except Exception:
        pass
    conn.commit()
    conn.close()


def unit_specs():
    units = []

    def add(key, name, mod_dir, kind, tag, system=None, shared_effects=False):
        units.append(dict(key=key, name=name, mod_dir=mod_dir, datatype=kind, tag=tag,
                          system=system, shared_effects=shared_effects))

    # 母舰复核版 02–10（07DG 无 manifest，跳过）
    for d in sorted(MOM.iterdir()):
        if not d.is_dir():
            continue
        if d.name in ("共用特效", "07DG 私人梦境与搜寻"):
            continue
        if (d / "主持" / "manifest.json").is_file():
            add(f"mosh/{d.name}", d.name, d, "mosh", d.name.split()[0], system="mother", shared_effects=True)
    # 匕首之心 01–04
    for b in DH_DIRS:
        if not b.is_dir():
            continue
        for d in sorted(b.iterdir()):
            if d.is_dir() and (d / "主持" / "manifest.json").is_file():
                add(f"dh/{d.name}", f"匕首之心 · {d.name}", d, "dh", "匕首之心", system="daggerheart")
    # 龙金之劫 26 节
    if DND_BASE.is_dir():
        for chap in sorted(DND_BASE.iterdir()):
            if not chap.is_dir():
                continue
            for sec in sorted(chap.iterdir()):
                if sec.is_dir() and (sec / "主持" / "manifest.json").is_file():
                    nm = f"龙金之劫 · {clean_name(chap.name)} · {clean_name(sec.name)}"
                    add(f"dnd/{chap.name}/{sec.name}", nm, sec, "dnd", "龙金之劫", system="dnd")
    # 唯一性检查
    names = [u["name"] for u in units]
    dups = {x for x in names if names.count(x) > 1}
    if dups:
        raise SystemExit(f"团名重复：{dups}")
    for u in units:
        u["id"] = str(uuid.uuid5(NS, "lantern-table/codex/" + u["key"]))
        if len(u["name"]) > 40:
            log(f"警告：团名超 40 字将被截断：{u['name']}")
            u["name"] = u["name"][:40]
    return units


def seed_mosh_unit(spec, path: Path, partitions: list[str] | None):
    mod = spec["mod_dir"]
    manifest = json.loads((mod / "主持" / "manifest.json").read_text(encoding="utf-8"))
    if isinstance(manifest, dict):
        manifest = list(manifest.values())
    db = DB(path)
    unit = spec["name"]
    cond_meta = load_cond_meta(mod, spec["datatype"], manifest)
    # 1) 素材入库
    ids = {}
    for e in manifest:
        rel = e.get("file") or ""
        f = resolve_file(mod, rel)
        if not f:
            raise SystemExit(f"{unit}: 找不到素材文件 {rel}")
        kind = KIND_MAP.get(e.get("kind"), "其他")
        node = str(e.get("node") or "")
        name = f"{e.get('id')} {e.get('title')}.{f.suffix.lower().lstrip('.')}"
        tags = f"{spec['tag']} {e.get('kind')} {node}"[:160]
        ids[str(e.get("id"))] = db.put_file(f, name, kind, tags)

    # 共用特效
    if spec.get("shared_effects"):
        fx_dir = MOM / "共用特效"
        if fx_dir.is_dir():
            for p in sorted(fx_dir.glob("*.png")):
                db.put_file(p, f"共用 {p.name}", "特效", f"{spec['tag']} 共用特效")

    # 2) 节点图
    is_05 = "一磅肉" in unit
    nmap, src = select_node_map(mod, manifest, unit, partitions, is_05)
    node_ids = {n["id"] for n in nmap["nodes"]}
    name2id = {n["name"]: n["id"] for n in nmap["nodes"]}

    def canon_of(raw: str) -> str:
        raw = str(raw or "").strip()
        if is_05 and partitions and re.match(r"^\d+_", raw):
            try:
                pi = int(raw.split("_", 1)[0])
                if f"P{pi}" in node_ids:
                    return f"P{pi}"
            except ValueError:
                pass
        if raw in node_ids:
            return raw
        if raw in name2id:
            return name2id[raw]
        for t in node_tokens(raw):
            if t in node_ids:
                return t
            if t in name2id:
                return name2id[t]
        return ""
    # 节点 JSON 文件存进素材库（供主持查阅/重置）
    ndir = mod / "主持" / "节点"
    if ndir.is_dir():
        for p in sorted(ndir.glob("*.json")):
            db.put_file(p, f"{spec['tag']}-节点-{p.name}", "地图", f"{spec['tag']} 节点图")

    # 3) 文档
    for p, kind in collect_docs(mod):
        db.put_file(p, f"{spec['tag']}-{p.name}", kind, f"{spec['tag']} 仅监守")

    # 4) 场景与变量
    scenes_raw = [e for e in manifest if e.get("kind") in SCENE_KINDS]
    vars_raw = [e for e in manifest if e.get("kind") in VAR_KINDS]

    def scene_parts(raw: str):
        raw = str(raw or "").strip()
        toks = node_tokens(raw)
        if spec["datatype"] == "mosh" and partitions and re.match(r"^\d+_", raw):
            try:
                pi = int(raw.split("_", 1)[0])
                if 0 <= pi < len(partitions):
                    toks = toks + [partitions[pi]]
            except ValueError:
                pass
        return raw, toks

    scenes = []
    total_dropped = 0
    for e in scenes_raw:
        raw, stoks = scene_parts(e.get("node"))
        sset = set(stoks)
        matched = []
        for v in vars_raw:
            vtoks = set(node_tokens(v.get("node")))
            if vtoks & sset:
                matched.append(v)
        objs = []
        for v in matched:
            vk = KIND_MAP.get(v.get("kind"), "其他")
            x, y, h = parse_pos(v.get("position"), vk)
            o = {"id": ids[str(v.get("id"))], "name": str(v.get("title"))[:60], "on": truthy(v.get("initial")),
                 "x": x, "y": y, "h": h}
            if truthy(v.get("portable")):
                o["portable"] = True
            if v.get("kind") in ("手卡", "线索手卡", "线索"):
                o["card"] = True
            attach_cond(o, cond_meta, str(v.get("id")))
            objs.append((v, o))
        objs.sort(key=lambda vo: (0 if vo[1]["on"] else 1, PRIORITY.get(KIND_MAP.get(vo[0].get("kind"), "其他"), 9)))
        if len(objs) > MAX_OBJ:
            total_dropped += len(objs) - MAX_OBJ
            objs = objs[:MAX_OBJ]
        note = f"【{e.get('kind')}·{raw}】{e.get('condition') or ''}（{e.get('page') or ''}）".strip()
        if len(matched) > MAX_OBJ:
            note += f"（另有 {len(matched) - MAX_OBJ} 个变量未自动挂载，见团素材库）"
        canon = canon_of(raw)
        scenes.append({
            "title": f"{e.get('id')} {e.get('title')}",
            "bg": ids[str(e.get("id"))],
            "node": canon,
            "text": "",
            "note": note,
            "objects": [o for _, o in objs],
        })
    at = 0
    for i, e in enumerate(scenes_raw):
        if truthy(e.get("initial")):
            at = i
            break
    theatre = {"scenes": scenes, "at": at, "revision": 1, "events": []}
    if spec.get("system"):
        theatre["system"] = spec["system"]
    db.store("theatre", theatre)
    db.store("node-map", {"rev": 1, "map": nmap})
    events = build_events(mod)
    db.store("events-list", {"items": events, "revision": 1})
    if spec.get("system") == "mother":
        db.store("skin", "orbit")
    db.close()
    return {"assets": len(set(ids.values())), "scenes": len(scenes), "vars": len(vars_raw),
            "nodes": len(nmap["nodes"]), "edges": len(nmap["edges"]), "node_src": src,
            "dropped_objs": total_dropped, "manifest": len(manifest), "at": at,
            "events": len(events)}


def seed_simple_unit(spec, path: Path):
    mod = spec["mod_dir"]
    manifest = json.loads((mod / "主持" / "manifest.json").read_text(encoding="utf-8"))
    if isinstance(manifest, dict):
        manifest = list(manifest.values())
    db = DB(path)
    unit = spec["name"]
    cond_meta = load_cond_meta(mod, spec["datatype"], manifest)
    ids = {}
    for e in manifest:
        f = resolve_file(mod, e.get("file") or "")
        if not f:
            raise SystemExit(f"{unit}: 找不到素材文件 {e.get('file')}")
        kind = KIND_MAP.get(e.get("kind"), "其他")
        name = f"{e.get('id')} {e.get('title')}.{f.suffix.lower().lstrip('.')}"
        tags = f"{spec['tag']} {e.get('kind')} {e.get('node') or ''}"[:160]
        ids[str(e.get("id"))] = db.put_file(f, name, kind, tags)

    nmap, src = select_node_map(mod, manifest, unit)
    node_ids = {n["id"] for n in nmap["nodes"]}
    name2id = {n["name"]: n["id"] for n in nmap["nodes"]}
    ndir = mod / "主持" / "节点"
    if ndir.is_dir():
        for p in sorted(ndir.glob("*.json")):
            db.put_file(p, f"{spec['tag']}-节点-{p.name}", "地图", f"{spec['tag']} 节点图")

    for p, kind in collect_docs(mod):
        db.put_file(p, f"{spec['tag']}-{p.name}", kind, f"{spec['tag']} 仅监守")

    scenes_raw = [e for e in manifest if e.get("kind") in SCENE_KINDS]
    vars_raw = [e for e in manifest if e.get("kind") in VAR_KINDS]
    scenes = []
    total_dropped = 0
    for e in scenes_raw:
        raw = str(e.get("node") or "").strip()
        sset = set(node_tokens(raw))
        # 匕首之心里变量可能把多个地点用「、」并列；场景节点名也可能在 name2id 中
        matched = [v for v in vars_raw if set(node_tokens(v.get("node"))) & sset]
        objs = []
        for v in matched:
            vk = KIND_MAP.get(v.get("kind"), "其他")
            x, y, h = parse_pos(v.get("position"), vk)
            o = {"id": ids[str(v.get("id"))], "name": str(v.get("title"))[:60], "on": truthy(v.get("initial")),
                 "x": x, "y": y, "h": h}
            if truthy(v.get("portable")):
                o["portable"] = True
            if v.get("kind") in ("手卡", "线索手卡", "线索"):
                o["card"] = True
            attach_cond(o, cond_meta, str(v.get("id")))
            objs.append((v, o))
        objs.sort(key=lambda vo: (0 if vo[1]["on"] else 1, PRIORITY.get(KIND_MAP.get(vo[0].get("kind"), "其他"), 9)))
        if len(objs) > MAX_OBJ:
            total_dropped += len(objs) - MAX_OBJ
            objs = objs[:MAX_OBJ]
        note = f"【{e.get('kind')}·{raw}】{e.get('condition') or ''}（{e.get('page') or ''}）".strip()
        if len(matched) > MAX_OBJ:
            note += f"（另有 {len(matched) - MAX_OBJ} 个变量未自动挂载，见团素材库）"
        canon = raw if raw in node_ids else name2id.get(raw, "")
        if not canon:
            for t in node_tokens(raw):
                if t in node_ids:
                    canon = t
                    break
                if t in name2id:
                    canon = name2id[t]
                    break
        scenes.append({
            "title": f"{e.get('id')} {e.get('title')}",
            "bg": ids[str(e.get("id"))],
            "node": canon,
            "text": "",
            "note": note,
            "objects": [o for _, o in objs],
        })
    at = 0
    for i, e in enumerate(scenes_raw):
        if truthy(e.get("initial")):
            at = i
            break
    theatre = {"scenes": scenes, "at": at, "revision": 1, "events": []}
    if spec.get("system"):
        theatre["system"] = spec["system"]
    db.store("theatre", theatre)
    db.store("node-map", {"rev": 1, "map": nmap})
    events = build_events(mod)
    db.store("events-list", {"items": events, "revision": 1})
    db.close()
    return {"assets": len(set(ids.values())), "scenes": len(scenes), "vars": len(vars_raw),
            "nodes": len(nmap["nodes"]), "edges": len(nmap["edges"]), "node_src": src,
            "dropped_objs": total_dropped, "manifest": len(manifest), "at": at,
            "events": len(events)}


def seed_02_via_script(out_dir: Path) -> tuple[Path, dict]:
    """在临时目录运行 work/y14full/seed_y14.mjs（已排演的 02 宇普西龙14号疑云配置）。"""
    seed_src = ROOT / "work" / "y14full" / "seed_y14.mjs"
    if not seed_src.is_file():
        raise SystemExit(f"找不到 {seed_src}")
    with tempfile.TemporaryDirectory(prefix="lt-seed02-") as td:
        tmp = Path(td)
        # 最小运行环境：seed_y14 只 import play/library.mjs、play/atlas.mjs → rules.mjs，
        # library() 会读 design-01/crypt.png、play/keeper.png、play/abbey.map.json
        shutil.copy2(ROOT / "rules.mjs", tmp / "rules.mjs")
        (tmp / "play").mkdir()
        for name in ("library.mjs", "atlas.mjs", "rulebooks.mjs", "module-doc.mjs"):
            shutil.copy2(ROOT / "play" / name, tmp / "play" / name)
        shutil.copy2(ROOT / "play" / "keeper.png", tmp / "play" / "keeper.png")
        shutil.copy2(ROOT / "play" / "abbey.map.json", tmp / "play" / "abbey.map.json")
        (tmp / "design-01").mkdir()
        shutil.copy2(ROOT / "design-01" / "crypt.png", tmp / "design-01" / "crypt.png")
        (tmp / "work" / "y14full").mkdir(parents=True)
        (tmp / "campaigns").mkdir()
        shutil.copy2(seed_src, tmp / "work" / "y14full" / "seed_y14.mjs")
        r = subprocess.run([str(NODE), "work/y14full/seed_y14.mjs"], cwd=str(tmp), capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=600)
        if r.returncode != 0:
            raise SystemExit(f"seed_y14 失败：\n{r.stdout[-1500:]}\n{r.stderr[-1500:]}")
        idx = sqlite3.connect(str(tmp / "campaigns" / "index.sqlite"))
        row = idx.execute("SELECT id,name FROM units").fetchone()
        idx.close()
        if not row:
            raise SystemExit("seed_y14 没有创建团")
        uid = row[0]
        dbf = tmp / "campaigns" / f"{uid}.sqlite"
        if not dbf.is_file():
            raise SystemExit(f"seed_y14 未生成 {dbf}")
        dest = out_dir / "campaigns" / f"{uuid.uuid5(NS, 'lantern-table/codex/mosh/02 宇普西龙14号疑云')}.sqlite"
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            dest.unlink()
        shutil.copy2(dbf, dest)
        # 补变量发现条件链 + 模组事件列表
        augment_02_db(dest, MOM / "02 宇普西龙14号疑云")
        conn = sqlite3.connect(str(dest))
        na = conn.execute("SELECT count(*) FROM assets").fetchone()[0]
        th = json.loads(conn.execute("SELECT doc FROM store WHERE id='theatre'").fetchone()[0])
        nm = json.loads(conn.execute("SELECT doc FROM store WHERE id='node-map'").fetchone()[0])
        evdoc = json.loads(conn.execute("SELECT doc FROM store WHERE id='events-list'").fetchone()[0])
        conn.close()
        info = {"assets": na, "scenes": len(th["scenes"]), "vars": 24, "nodes": len(nm["map"]["nodes"]),
                "edges": len(nm["map"].get("edges", [])), "node_src": "seed_y14 初始.json",
                "dropped_objs": 0, "manifest": 66, "at": 0, "via": "seed_y14.mjs",
                "events": len(evdoc.get("items", []))}
        return dest, info


def read_partitions() -> list[str] | None:
    p = MOM / "05 一磅肉" / "主持" / "分区视角.csv"
    if not p.is_file():
        return None
    out = []
    with open(p, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            x = (row.get("分区") or "").strip()
            if x and x not in out:
                out.append(x)
    return out


def validate(p: Path, info: dict) -> list[str]:
    errs = []
    conn = sqlite3.connect(str(p))
    try:
        assets = {r[0]: (r[1], r[2]) for r in conn.execute("SELECT id,kind,mime FROM assets")}
        th = json.loads(conn.execute("SELECT doc FROM store WHERE id='theatre'").fetchone()[0])
        nm = json.loads(conn.execute("SELECT doc FROM store WHERE id='node-map'").fetchone()[0])["map"]
        scenes = th.get("scenes", [])
        if not scenes:
            errs.append("无场景")
        for i, s in enumerate(scenes):
            bg = s.get("bg")
            if bg not in assets or not (assets[bg][1] or "").startswith("image/"):
                errs.append(f"scene{i} bg 无效")
            objs = s.get("objects") or []
            if len(objs) > 20:
                errs.append(f"scene{i} 对象>20")
            for o in objs:
                if o.get("id") not in assets or not (assets[o["id"]][1] or "").startswith("image/"):
                    errs.append(f"scene{i} obj 无效 {o.get('id')}")
                if not (isinstance(o.get("x"), int) and 0 <= o["x"] <= 100 and isinstance(o.get("y"), int) and 0 <= o["y"] <= 100 and isinstance(o.get("h"), int) and 5 <= o["h"] <= 100):
                    errs.append(f"scene{i} obj 坐标非法")
            nd = s.get("node") or ""
            if nd and nd not in {n["id"] for n in nm["nodes"]}:
                errs.append(f"scene{i} node {nd} 不在节点图")
        if not (isinstance(nm.get("title"), str) and 0 < len(nm["title"]) <= 40):
            errs.append("节点图标题非法")
        ns = nm.get("nodes", [])
        if not (1 <= len(ns) <= 100):
            errs.append("节点数非法")
        ids = [n["id"] for n in ns]
        if len(ids) != len(set(ids)):
            errs.append("节点 id 重复")
        for n in ns:
            if not (isinstance(n.get("name"), str) and 0 < len(n["name"]) <= 12):
                errs.append(f"节点名非法: {n.get('name')}")
            if not (32 <= n.get("x", 0) <= 608 and 28 <= n.get("y", 0) <= 344):
                errs.append(f"节点坐标越界: {n}")
        if len(nm.get("edges", [])) > 250 or any(not (isinstance(e, list) and len(e) == 2 and e[0] in ids and e[1] in ids and e[0] != e[1]) for e in nm.get("edges", [])):
            errs.append("边非法")
        if nm.get("current") not in nm.get("known", []):
            errs.append("current 不在 known")
    except Exception as e:
        errs.append(f"校验异常：{e}")
    finally:
        conn.close()
    return errs[:20]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="stage 目录（包含 server.mjs 的那一层）")
    ap.add_argument("--only", default="", help="逗号关键字过滤 unit key（测试用）")
    ap.add_argument("--copy-to-other", default="", help="把生成的 campaigns 与 room.sqlite 也复制到该目录（例如另一份 stage）")
    ap.add_argument("--report", default="", help="校验报告 JSON 输出路径（默认 <out>/seed_report.json）")
    args = ap.parse_args()
    out = Path(args.out)
    if not (out / "server.mjs").is_file():
        raise SystemExit(f"--out 不是应用目录：{out}")

    units = unit_specs()
    only = [x.strip() for x in args.only.split(",") if x.strip()]
    if only:
        units = [u for u in units if any(k in u["key"] for k in only)]
    if not units:
        raise SystemExit("没有匹配的单元")

    campaigns = out / "campaigns"
    campaigns.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    partitions = read_partitions()
    report = []
    idx = sqlite3.connect(str(campaigns / "index.sqlite"))
    idx.execute("DROP TABLE IF EXISTS units")
    idx.execute("CREATE TABLE units(id TEXT PRIMARY KEY,name TEXT UNIQUE,system TEXT)")

    for i, u in enumerate(units):
        t1 = time.time()
        if u["key"] == "mosh/02 宇普西龙14号疑云":
            dest, info = seed_02_via_script(out)
        else:
            dest = campaigns / f"{u['id']}.sqlite"
            if u["datatype"] == "mosh":
                info = seed_mosh_unit(u, dest, partitions)
            else:
                info = seed_simple_unit(u, dest)
        idx.execute("INSERT INTO units VALUES(?,?,?)", (u["id"], u["name"], u.get("system") or None))
        if u["key"] == "mosh/02 宇普西龙14号疑云":
            shutil.copy2(dest, out / "room.sqlite")
        errs = validate(dest, info)
        mb = dest.stat().st_size / 1048576
        report.append({"key": u["key"], "name": u["name"], "id": u["id"], **info, "mb": round(mb, 1),
                       "errors": errs, "sec": round(time.time() - t1, 1)})
        log(f"{i + 1}/{len(units)} {u['name']} | 素材 {info['assets']} 场景 {info['scenes']} 节点 {info['nodes']} | {mb:.1f}MB | {time.time() - t1:.1f}s" + (f" | 错误 {errs[:3]}" if errs else ""))
    idx.commit()
    idx.close()

    bad = [r for r in report if r["errors"]]
    if bad:
        print(json.dumps(bad, ensure_ascii=False, indent=1))
        raise SystemExit(f"{len(bad)} 个团校验失败")
    # 报告
    rep_path = Path(args.report) if args.report else (Path(args.out) / "seed_report.json")
    rep_path.parent.mkdir(parents=True, exist_ok=True)
    rep_path.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    if args.copy_to_other:
        dst = Path(args.copy_to_other)
        for p in sorted(campaigns.glob("*.sqlite")):
            shutil.copy2(p, dst / "campaigns" / p.name)
        if (out / "room.sqlite").is_file():
            shutil.copy2(out / "room.sqlite", dst / "room.sqlite")
    log(f"完成：{len(report)} 个团，总耗时 {time.time() - t0:.0f}s；默认团已写 room.sqlite")


if __name__ == "__main__":
    main()
