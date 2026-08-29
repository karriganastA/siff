"""上影节淘票票抢票主脚本（真机 / adb 版）。

流程: 连真机(USB) → 对齐服务器时间 → 预热(确认停在"我的日程"页, 定位目标场次)
     → 卡点 → 点目标场次"购买" → 进原生选座页 → 自动选座 → 点"确认选座"
     → 停在订单/支付页(人工付款) ; 全程检测验证码。

用法:
  python src/grab.py --config config.yaml             # 正式抢票
  python src/grab.py --config config.yaml --dry-run   # 演练: 仅连接+定位校验, 不卡点不下单
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from datetime import datetime

import yaml

from adbkit import Adb
import seat as SEAT
from time_sync import ServerClock, parse_cst_to_ms

log = logging.getLogger("grab")

CAPTCHA_TEXTS = ["请完成", "拖动滑块", "向右滑动", "安全验证", "请按住", "滑块", "验证码"]


def load_config(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def setup_logging(cfg: dict) -> None:
    logcfg = cfg.get("log", {}) or {}
    level = getattr(logging, str(logcfg.get("level", "INFO")).upper(), logging.INFO)
    log_dir = logcfg.get("dir", "logs")
    os.makedirs(log_dir, exist_ok=True)
    fname = os.path.join(log_dir, f"grab_{datetime.now():%Y%m%d_%H%M%S}.log")
    fmt = "%(asctime)s.%(msecs)03d [%(levelname)s] %(name)s: %(message)s"
    logging.basicConfig(level=level, format=fmt, datefmt="%H:%M:%S",
                        handlers=[logging.StreamHandler(), logging.FileHandler(fname, encoding="utf-8")])
    log.info("日志: %s", fname)


def alarm(times: int = 8) -> None:
    for _ in range(times):
        sys.stdout.write("\a"); sys.stdout.flush(); time.sleep(0.25)


def detect_captcha(adb: Adb, xml: str, beep: bool = True) -> bool:
    if any(t in xml for t in CAPTCHA_TEXTS):
        log.warning("⚠️ 疑似验证码/安全验证! 请立刻在手机上手动完成验证!(响铃)")
        if beep:
            alarm(6)
        return True
    return False


def find_buy_button(adb: Adb, cfg: dict, xml: str | None = None):
    """在目标场次卡片找"购买"按钮节点; 找不到返回 None。"""
    tgt = cfg.get("target", {}) or {}
    movie = tgt.get("movie", "")
    buy_texts = tgt.get("buy_texts", ["购买", "立即购买", "去购买", "选座购买", "抢票"])
    xml = xml if xml is not None else adb.dump()

    movie_cy = None
    if movie:
        for n in adb.find(xml=xml, text=movie):
            movie_cy = n.cy
            break

    cands = []
    for t in buy_texts:
        cands.extend(adb.find(xml=xml, text=t))
    if not cands:
        return None
    if movie_cy is not None:
        cands.sort(key=lambda n: abs(n.cy - movie_cy))
        if abs(cands[0].cy - movie_cy) < 240:  # 同一卡片
            return cands[0]
    return cands[0]


def in_schedule_page(adb: Adb, cfg: dict, xml: str) -> bool:
    movie = (cfg.get("target", {}) or {}).get("movie", "")
    return bool(movie) and movie in xml


def run(cfg: dict, dry_run: bool = False) -> None:
    tgt = cfg.get("target", {}) or {}
    sch = cfg.get("schedule", {}) or {}
    order = cfg.get("order", {}) or {}
    beh = cfg.get("behavior", {}) or {}
    cap_beep = bool((cfg.get("captcha", {}) or {}).get("beep_on_detect", True))
    buy_xy = tgt.get("buy_xy") or []
    poll_ms = int(beh.get("poll_interval_ms", 120))
    retries = int(beh.get("click_retry", 80))

    clock = ServerClock()
    if sch.get("align_server_time", True) and not dry_run:
        clock.sync()

    adb = Adb(serial=(cfg.get("device", {}) or {}).get("serial") or None)
    adb.ensure_device()
    adb.wake()
    adb.keep_awake(True)  # 防息屏(USB常亮)
    log.info("设备: %s | 当前Activity: %s", adb.serial, adb.current_activity())

    xml = adb.dump()
    if dry_run:
        log.info("===== 演练(dry-run) =====")
        log.info("在'我的日程'页: %s", in_schedule_page(adb, cfg, xml))
        btn = find_buy_button(adb, cfg, xml)
        if btn:
            log.info("找到购买按钮: text=%r 坐标=(%d,%d)", btn.text, btn.cx, btn.cy)
        else:
            log.info("当前无'购买'按钮(开票前是'12:00开售'属正常); fallback坐标 buy_xy=%s", buy_xy)
        log.info("目标影片[%s] 场次[%s]", tgt.get("movie"), tgt.get("show_time"))
        return

    # 预热: 确认在日程页
    if not in_schedule_page(adb, cfg, xml):
        log.warning("⚠️ 当前不在'我的日程'页(未识别到影片[%s])，请手动切到我的日程页!", tgt.get("movie"))

    start_ms = parse_cst_to_ms(sch["start_time"])
    preheat_s = int(sch.get("preheat_seconds", 60))
    while (start_ms - clock.now_ms()) / 1000.0 > preheat_s:
        time.sleep(min((start_ms - clock.now_ms()) / 1000.0 - preheat_s, 10))
        log.info("距开抢 %.1fs (服务器 %s)", (start_ms - clock.now_ms()) / 1000.0, clock.fmt_now())

    lead = float(sch.get("fire_lead_ms", 120))
    log.info("⏳ 卡点等待至 %s (提前 %.0fms)", sch["start_time"], lead)
    clock.sleep_until(start_ms - lead)
    log.info("🚀 开抢! 服务器时间 %s", clock.fmt_now())

    # 开抢循环: 优先狂点目标坐标(快, 无需dump), 每隔几次 dump 找购买按钮校正 + 查验证码
    entered = False
    for i in range(retries):
        act = adb.current_activity()
        if "SelectSeatActivity" in act:
            entered = True
            break
        if buy_xy:
            adb.tap(buy_xy[0], buy_xy[1])
            if "SelectSeatActivity" in adb.current_activity():  # tap后立即检测,进选座页就停手
                entered = True
                break
        if i % 6 == 5:  # 周期性 dump 校正(防按钮位置变) + 查验证码
            xml = adb.dump()
            detect_captcha(adb, xml, cap_beep)
            btn = find_buy_button(adb, cfg, xml)
            if btn:
                adb.tap_node(btn)
                if "SelectSeatActivity" in adb.current_activity():
                    entered = True
                    break
        if i % 10 == 0:
            log.info("[%d] 开抢中... act=%s", i, act)
        time.sleep(0.1)

    if entered:
        log.info("✅ 已进入选座页")
    else:
        log.error("多次尝试未进入选座页, 请人工接管!(响铃)")
        alarm(10)
        return

    # 选座
    xml = adb.dump()
    detect_captcha(adb, xml, cap_beep)
    status = SEAT.pick_seats(adb, cfg)
    log.info("选座结果: %s", status)
    if status == SEAT.SOLDOUT:
        log.error("售罄, 结束"); alarm(); return
    if status == SEAT.NEED_MANUAL:
        log.warning("⚠️ 需人工选座! 请立刻在手机上点选座位(响铃), 选好后我继续点确认")
        alarm(12)
        # 等你手动选座: 出现 buy_ticket_text 即认为已选
        for _ in range(60):
            if adb.find(text="确认选座") or adb.find(rid="buy_ticket_text"):
                break
            time.sleep(0.5)

    # 点"确认选座"
    if order.get("auto_submit_order", True):
        for _ in range(10):
            btns = adb.find(rid="buy_ticket_text") or adb.find(text="确认选座")
            if btns:
                adb.tap_node(btns[0])
                log.info("点击确认选座: %r", btns[0].text)
                break
            time.sleep(poll_ms / 1000.0)

    # 停在订单/支付页, 人工付款
    time.sleep(0.6)
    xml = adb.dump()
    detect_captcha(adb, xml, cap_beep)
    log.info("🎉 已提交选座! 当前Activity: %s", adb.current_activity())
    log.info("请立刻在手机上核对订单并【手动完成支付】! 账户同时只能留1笔未付款订单!")
    alarm(10)


def main() -> None:
    ap = argparse.ArgumentParser(description="上影节淘票票抢票(真机adb版)")
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    cfg = load_config(args.config)
    setup_logging(cfg)
    try:
        run(cfg, dry_run=args.dry_run)
    except KeyboardInterrupt:
        log.warning("用户中断")
    except Exception as e:
        log.exception("运行异常: %s", e)


if __name__ == "__main__":
    main()
