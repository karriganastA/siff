"""选座逻辑（adb + 颜色识别版，已实测）。

选座页 SelectSeatActivity 的座位是原生 View(content-desc="X排Y座")，但 content-desc
**不区分可选/已售**。用截图颜色区分：
  可选 = 白(R,G,B≈255)   已售(红蟹) = 橙(如255,194,130)   已选 = 绿
策略：截图采样每个座位中心颜色，仅在"白色可选"座位里挑连座，自动避开已售。
"""
from __future__ import annotations

import logging
import os
import re
import time

log = logging.getLogger("seat")

OK = "ok"
PARTIAL = "partial"
NEED_MANUAL = "manual"
SOLDOUT = "soldout"
FAIL = "fail"

SEAT_RE = re.compile(r"(\d+)排(\d+)座")
SEAT_NAME_RID = "seat_name"
SOLDOUT_HINTS = ["已售罄", "售罄", "满座", "已满座", "无可选", "暂无余票", "已结束", "已停售"]
_SHOT = "ui_dumps/_seatshot.png"
_WHITE = 225  # 可选座位中心 RGB 阈值(白)


def _seat_nodes(adb, xml):
    out = []
    for n in adb.nodes(xml):
        m = SEAT_RE.search(n.desc or "")
        if m and n.cls.endswith("View"):
            out.append((int(m.group(1)), int(m.group(2)), n))
    return out


def _selected_names(adb, xml=None):
    xml = xml if xml is not None else adb.dump()
    return {n.text for n in adb.nodes(xml) if SEAT_NAME_RID in n.rid and SEAT_RE.search(n.text or "")}


def _free_seats(adb, seat_nodes):
    """用截图颜色过滤出"白色可选"座位；无 PIL/截图失败则降级返回全部。"""
    try:
        from PIL import Image
    except Exception:
        log.warning("无 PIL, 跳过颜色过滤(可能选到已售)")
        return seat_nodes
    os.makedirs("ui_dumps", exist_ok=True)
    if not adb.screenshot(_SHOT):
        log.warning("截图失败, 跳过颜色过滤")
        return seat_nodes
    try:
        img = Image.open(_SHOT).convert("RGB")
    except Exception:
        return seat_nodes
    W, H = img.size
    free = []
    for r, c, n in seat_nodes:
        x, y = n.cx, n.cy
        if not (0 <= x < W and 0 <= y < H):
            continue
        R, G, B = img.getpixel((x, y))[:3]
        if R >= _WHITE and G >= _WHITE and B >= _WHITE:  # 白=可选
            free.append((r, c, n))
    log.info("颜色过滤: 总座位 %d -> 可选(白) %d", len(seat_nodes), len(free))
    return free


def _choose(cands, count, prefer_adjacent, strategy):
    """从候选 [(row,col,node)] 里挑 count 个，尽量同排连座、靠中间。"""
    if not cands:
        return []
    rows = {}
    for r, c, n in cands:
        rows.setdefault(r, []).append((c, n))
    sorted_rows = sorted(rows)
    if strategy == "back":
        sorted_rows = sorted(rows, reverse=True)
    elif strategy in ("center", "auto"):
        mid = sorted_rows[len(sorted_rows) // 2]
        sorted_rows = sorted(sorted_rows, key=lambda r: abs(r - mid))
    for r in sorted_rows:
        seats = sorted(rows[r])
        if prefer_adjacent and count > 1:
            for i in range(len(seats) - count + 1):
                win = seats[i:i + count]
                if win[-1][0] - win[0][0] == count - 1:  # 连续座号
                    return [(r, c, n) for c, n in win]
        if len(seats) >= count:
            midi = max(0, len(seats) // 2 - count // 2)
            picked = seats[midi:midi + count]
            if len(picked) == count:
                return [(r, c, n) for c, n in picked]
    flat = [(r, c, n) for r in sorted_rows for c, n in sorted(rows[r])]
    return flat[:count]


def pick_seats(adb, cfg) -> str:
    sc = cfg.get("seat", {}) or {}
    count = int(sc.get("count", 1))
    manual = sc.get("manual_seats") or []
    prefer = bool(sc.get("prefer_adjacent", True))
    strategy = sc.get("strategy", "auto")
    deadline = time.time() + float(sc.get("max_pick_seconds", 8))

    xml = adb.dump()
    if any(h in xml for h in SOLDOUT_HINTS):
        log.error("该场次售罄 / 无可选座位")
        return SOLDOUT

    if manual:
        nodes = {f"{r}排{c}座": n for r, c, n in _seat_nodes(adb, xml)}
        for name in manual:
            if name in nodes:
                adb.tap_node(nodes[name])
                log.info("点选指定座位 %s", name)
                time.sleep(0.2)
            else:
                log.warning("座位 %s 不在座位图", name)
        return OK if len(_selected_names(adb)) >= 1 else FAIL

    tried = set()
    while time.time() < deadline:
        xml = adb.dump()                       # 每轮仅 dump 一次(提速)
        sel = _selected_names(adb, xml)
        need = count - len(sel)
        if need <= 0:
            log.info("✅ 已选满 %d 个: %s", count, sel)
            return OK
        allseats = [(r, c, n) for r, c, n in _seat_nodes(adb, xml) if (r, c) not in tried]
        free = _free_seats(adb, allseats)
        if not free:
            time.sleep(0.2)
            continue
        for r, c, n in _choose(free, need, prefer, strategy):
            tried.add((r, c))
            adb.tap_node(n)
            time.sleep(0.15)
        time.sleep(0.25)

    sel = _selected_names(adb)
    if len(sel) >= count:
        return OK
    if sel:
        log.warning("仅选到 %d/%d 个座位", len(sel), count)
        return PARTIAL
    log.warning("未能自动选座, 转人工")
    return NEED_MANUAL
