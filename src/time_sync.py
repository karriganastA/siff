"""服务器时间对齐: 与阿里(淘票票)服务器对齐，实现毫秒级卡点。

原理: 调用阿里 mtop 时间戳接口(返回服务器毫秒)，多次取样选 RTT 最小的一次，
估算服务器时钟与本地时钟的偏移 offset; 卡点时 校正时间 = 本地时间 + offset。
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta, timezone

import requests

log = logging.getLogger("timesync")

CST = timezone(timedelta(hours=8))  # 北京时间

# 阿里 mtop 服务器时间戳接口(返回毫秒)
TIMESTAMP_APIS = [
    "https://acs.m.taobao.com/gw/mtop.common.getTimestamp/*/",
    "http://api.m.taobao.com/rest/api3.do?api=mtop.common.getTimestamp",
]

_HEADERS = {"User-Agent": "Mozilla/5.0 (Linux; Android 12) AppleWebKit/537.36"}


def parse_cst_to_ms(s: str) -> float:
    """把 '2026-06-05 12:00:00.000'(北京时间) 解析为 epoch 毫秒。"""
    for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S"):
        try:
            dt = datetime.strptime(s.strip(), fmt).replace(tzinfo=CST)
            return dt.timestamp() * 1000.0
        except ValueError:
            continue
    raise ValueError(f"无法解析开抢时间: {s} (示例: 2026-06-05 12:00:00.000)")


def _fetch_server_ms(url: str, timeout: float = 2.0):
    t0 = time.time()
    p0 = time.perf_counter()
    r = requests.get(url, timeout=timeout, headers=_HEADERS, proxies={"http": None, "https": None})
    rtt = (time.perf_counter() - p0) * 1000.0
    data = r.json()
    t = None
    if isinstance(data, dict):
        d = data.get("data") or {}
        t = d.get("t") or d.get("time") or d.get("timestamp")
    if t is None:
        raise ValueError(f"无法解析时间戳响应: {data}")
    server_ms = int(t)
    local_mid_ms = t0 * 1000.0 + rtt / 2.0  # 请求往返中点对应的本地时刻
    return server_ms, rtt, local_mid_ms


class ServerClock:
    def __init__(self):
        self.offset_ms = 0.0  # 服务器 - 本地
        self.synced = False
        self.best_rtt = None

    def sync(self, samples: int = 6) -> bool:
        best = None
        for api in TIMESTAMP_APIS:
            for _ in range(samples):
                try:
                    server_ms, rtt, local_mid = _fetch_server_ms(api)
                    offset = server_ms - local_mid
                    if best is None or rtt < best[0]:
                        best = (rtt, offset)
                    log.debug("采样 %s rtt=%.0fms offset=%.0fms", api, rtt, offset)
                except Exception as e:
                    log.debug("时间采样失败(%s): %s", api, e)
                time.sleep(0.05)
            if best:
                break
        if best:
            self.best_rtt, self.offset_ms = best
            self.synced = True
            log.info("服务器时间对齐完成: offset=%+.0fms (最优RTT=%.0fms)", self.offset_ms, self.best_rtt)
        else:
            log.warning("⚠️ 服务器时间对齐失败, 退回本地系统时间(请务必校准本机时间!)")
        return self.synced

    def now_ms(self) -> float:
        return time.time() * 1000.0 + self.offset_ms

    def fmt_now(self) -> str:
        dt = datetime.fromtimestamp(self.now_ms() / 1000.0, tz=CST)
        return dt.strftime("%H:%M:%S.%f")[:-3]

    def sleep_until(self, target_ms: float, spin_ms: float = 60.0, on_fire=None) -> None:
        """睡到 target_ms(服务器时间)。最后 spin_ms 自旋以提高精度。"""
        while True:
            remaining = target_ms - self.now_ms()
            if remaining <= 0:
                break
            if remaining > spin_ms:
                # 渐进逼近, 避免一次睡过头
                time.sleep(max((remaining - spin_ms) / 2000.0, 0.001))
            else:
                while self.now_ms() < target_ms:
                    pass  # 自旋
                break
        if on_fire:
            on_fire()
