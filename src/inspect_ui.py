"""抓取当前淘票票页面的控件树 + 截图，用于校准 locators.py 的文本/选择器。

用法: 先把淘票票停在你想分析的页面(我的日程 / 选座页 / 订单页), 再运行:
    python src/inspect_ui.py --config config.yaml

输出: ui_dumps/dump_*.xml (控件树)、ui_dumps/shot_*.png (截图)，并在终端打印
有文本/可点击的关键控件，便于把真实按钮文案/resource-id 填回 config 与 locators。
"""
from __future__ import annotations

import argparse
import os
import re
from datetime import datetime

import device as D


def _attr(tag: str, name: str) -> str:
    m = re.search(rf'{name}="([^"]*)"', tag)
    return m.group(1) if m else ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--outdir", default="ui_dumps")
    args = ap.parse_args()

    cfg = D.load_config(args.config)
    D.setup_logging(cfg)
    driver = D.init_driver(cfg)
    os.makedirs(args.outdir, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")

    xml = driver.page_source
    xml_path = os.path.join(args.outdir, f"dump_{ts}.xml")
    with open(xml_path, "w", encoding="utf-8") as f:
        f.write(xml)
    print(f"\n控件树已保存: {xml_path}")

    try:
        png = os.path.join(args.outdir, f"shot_{ts}.png")
        driver.get_screenshot_as_file(png)
        print(f"截图已保存: {png}")
    except Exception as e:
        print(f"截图失败: {e}")

    print("\n==== 有文本 / 可点击的控件 ====")
    for m in re.finditer(r"<[^>]+>", xml):
        tag = m.group(0)
        text = _attr(tag, "text")
        desc = _attr(tag, "content-desc")
        clickable = _attr(tag, "clickable")
        if text or desc or clickable == "true":
            cls = _attr(tag, "class").split(".")[-1]
            rid = _attr(tag, "resource-id")
            bounds = _attr(tag, "bounds")
            print(f"[{cls}] text={text!r} desc={desc!r} id={rid} clickable={clickable} bounds={bounds}")

    try:
        print("\n当前 Activity:", driver.current_activity)
    except Exception:
        pass
    driver.quit()


if __name__ == "__main__":
    main()
