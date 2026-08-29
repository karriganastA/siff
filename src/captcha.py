"""滑块/安全验证码检测 + 响铃提醒 + 暂停人工处理。

模拟器极易触发淘票票滑块验证码，自动绕过很不稳定且违规风险高。
本模块采取**最务实**策略: 检测到验证码就响铃 + 持续提醒，让你在
模拟器/真机上手动滑过；脚本暂停等待，过验证后自动继续。
"""
from __future__ import annotations

import logging
import sys
import threading
import time

import device as D

log = logging.getLogger("captcha")


def _beep_loop(stop_evt: threading.Event):
    while not stop_evt.is_set():
        try:
            sys.stdout.write("\a")
            sys.stdout.flush()
        except Exception:
            pass
        time.sleep(0.8)


def is_present(driver, texts) -> bool:
    return D.page_has_any(driver, texts, partial=True)


def wait_until_cleared(driver, texts, timeout: float = 120.0, beep: bool = True) -> bool:
    """检测到验证码: 响铃提醒并等待人工处理。返回是否在超时前清除。"""
    if not is_present(driver, texts):
        return True
    log.warning("⚠️ 检测到验证码/安全验证! 请立即在设备上手动完成滑动验证!!! (响铃提醒中)")
    stop_evt = threading.Event()
    beeper = None
    if beep:
        beeper = threading.Thread(target=_beep_loop, args=(stop_evt,), daemon=True)
        beeper.start()
    deadline = time.time() + timeout
    try:
        while time.time() < deadline:
            if not is_present(driver, texts):
                log.info("✅ 验证码已通过, 继续抢票")
                return True
            time.sleep(0.4)
        log.error("验证码等待超时(%.0fs)未通过", timeout)
        return False
    finally:
        stop_evt.set()


def guard(driver, texts, beep: bool = True) -> bool:
    """一次性检查并(如有)处理验证码。无验证码返回 True。"""
    if not texts:
        return True
    if is_present(driver, texts):
        return wait_until_cleared(driver, texts, beep=beep)
    return True
