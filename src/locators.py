"""淘票票控件定位策略(集中管理)。

淘票票版本更新会改控件，**适配新版本时主要改这里**即可。
策略: 优先用文本/描述匹配(对版本变化最鲁棒)，配合坐标点击。
用 src/inspect_ui.py 抓取真实页面控件来校准下面的文本/资源 id。
"""
from __future__ import annotations


def _esc(text: str) -> str:
    """xpath 文本里同时含单双引号时用 concat 兜底。"""
    if '"' not in text:
        return f'"{text}"'
    if "'" not in text:
        return f"'{text}'"
    parts = text.split('"')
    return "concat(" + ", '\"', ".join(f'"{p}"' for p in parts) + ")"


def xpath_text(text: str, partial: bool = True) -> str:
    val = _esc(text)
    if partial:
        return f'(contains(@text, {val}) or contains(@content-desc, {val}))'
    return f'(@text={val} or @content-desc={val})'


def xpath_any_text(texts, partial: bool = True) -> str:
    """生成匹配任一文本的 xpath: //*[cond1 or cond2 ...]"""
    conds = " or ".join(xpath_text(t, partial=partial) for t in texts)
    return f"//*[{conds}]"


# ---- 通用页面判定 fallback 文本(配合 config 里的可配置项使用) ----

# 选座页特征文本(命中其一即认为已进入选座页)
SEAT_PAGE_HINTS = ["选座", "银幕", "屏幕", "已售", "可选座位", "座位"]

# 订单/确认页特征
ORDER_PAGE_HINTS = ["确认订单", "订单详情", "待支付", "应付", "总计", "提交订单"]

# 支付页特征
PAY_PAGE_HINTS = ["立即支付", "确认支付", "支付方式", "收银台", "待支付"]

# 售罄/失败特征
SOLDOUT_HINTS = ["已售罄", "售罄", "已满座", "无可选座位", "已结束", "暂无余票"]

# 座位元素的 content-desc 常见关键词(部分版本座位为可识别 View)
SEAT_DESC_KEYWORDS = ["排", "座"]
SEAT_AVAILABLE_KEYWORDS = ["可选", "可售", "available"]
SEAT_TAKEN_KEYWORDS = ["已售", "已选", "锁定", "不可选", "sold"]
