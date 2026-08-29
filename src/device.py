"""设备连接与通用操作工具。

- 加载 config.yaml
- 初始化 Appium(UiAutomator2) driver，连接到已登录淘票票的安卓设备/模拟器
- 高速点击(mobile: clickGesture，比 element.click 快)
- 按文本集合查找元素 / 点击(坐标点击，规避控件 clickable 属性不一致的问题)
"""
from __future__ import annotations

import logging
import os
import random
import time
from datetime import datetime

import yaml

from appium import webdriver
from appium.options.android import UiAutomator2Options
from appium.webdriver.common.appiumby import AppiumBy

import locators as S

log = logging.getLogger("device")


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
    datefmt = "%H:%M:%S"
    handlers = [logging.StreamHandler(), logging.FileHandler(fname, encoding="utf-8")]
    logging.basicConfig(level=level, format=fmt, datefmt=datefmt, handlers=handlers)
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    log.info("日志文件: %s", fname)


def init_driver(cfg: dict):
    """连接到当前前台已是淘票票的设备。

    设计: 不主动冷启动 App(慢且易丢失页面位置)。请在运行前手动把淘票票
    停在「我的日程」页, 脚本直接 attach 当前界面操作, 最快最稳。
    """
    appium_cfg = cfg.get("appium", {}) or {}
    app_cfg = cfg.get("app", {}) or {}
    server_url = appium_cfg.get("server_url", "http://127.0.0.1:4723")
    udid = (appium_cfg.get("udid") or "").strip()

    opts = UiAutomator2Options()
    opts.platform_name = "Android"
    opts.automation_name = "UiAutomator2"
    opts.no_reset = bool(app_cfg.get("no_reset", True))
    opts.full_reset = bool(app_cfg.get("full_reset", False))
    opts.new_command_timeout = 600
    if udid:
        opts.udid = udid

    activity = (app_cfg.get("activity") or "").strip()
    package = (app_cfg.get("package") or "").strip()
    if activity and package:
        opts.app_package = package
        opts.app_activity = activity
    # activity 为空: 不指定启动入口, attach 到当前前台界面

    # 抢票性能优化
    opts.set_capability("disableWindowAnimation", True)
    opts.set_capability("waitForIdleTimeout", 0)
    opts.set_capability("skipDeviceInitialization", True)
    opts.set_capability("skipServerInstallation", False)
    opts.set_capability("ignoreUnimportantViews", True)

    log.info("连接 Appium: %s (udid=%s)", server_url, udid or "auto")
    driver = webdriver.Remote(server_url, options=opts)
    try:
        driver.update_settings({"waitForIdleTimeout": 0, "actionAcknowledgmentTimeout": 50})
    except Exception:
        pass
    log.info("已连接设备, 当前 Activity: %s", _safe_activity(driver))
    return driver


def _safe_activity(driver) -> str:
    try:
        return driver.current_activity or "?"
    except Exception:
        return "?"


def el_center(el) -> tuple[int, int]:
    r = el.rect
    return int(r["x"] + r["width"] / 2), int(r["y"] + r["height"] / 2)


def fast_click_xy(driver, x: int, y: int, humanize: bool = True) -> None:
    if humanize:
        x += random.randint(-3, 3)
        y += random.randint(-3, 3)
    driver.execute_script("mobile: clickGesture", {"x": int(x), "y": int(y)})


def fast_click(driver, el, humanize: bool = True) -> None:
    x, y = el_center(el)
    fast_click_xy(driver, x, y, humanize=humanize)


def find_by_texts(driver, texts, partial: bool = True):
    """一次性按多个文本(或关系)查找, 返回元素列表(可能为空)。"""
    if not texts:
        return []
    xpath = S.xpath_any_text(texts, partial=partial)
    try:
        return driver.find_elements(AppiumBy.XPATH, xpath)
    except Exception as e:
        log.debug("find_by_texts 失败: %s", e)
        return []


def find_first_by_texts(driver, texts, partial: bool = True):
    els = find_by_texts(driver, texts, partial=partial)
    return els[0] if els else None


def tap_first_by_texts(driver, texts, partial: bool = True, humanize: bool = True) -> bool:
    el = find_first_by_texts(driver, texts, partial=partial)
    if el is None:
        return False
    try:
        fast_click(driver, el, humanize=humanize)
        return True
    except Exception as e:
        log.debug("点击失败, 尝试 element.click(): %s", e)
        try:
            el.click()
            return True
        except Exception:
            return False


def page_has_any(driver, texts, partial: bool = True) -> bool:
    return find_first_by_texts(driver, texts, partial=partial) is not None
