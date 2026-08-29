"""adb 命令封装（直接驱动安卓，免 Appium）。

通过 subprocess 调用 adb(.exe)，提供：设备自动选择、点击/滑动、控件树 dump 与解析
(按 text/content-desc/resource-id 找元素拿坐标)、截图、当前 Activity 查询与等待。

适配本项目场景：H5 页用坐标点击，原生页(选座)用控件定位。
"""
from __future__ import annotations

import logging
import os
import re
import subprocess
import time
from dataclasses import dataclass

log = logging.getLogger("adb")

# 默认 adb 候选路径（按顺序探测）。可用环境变量 TPP_ADB 覆盖。
_DEFAULT_ADB_CANDIDATES = [
    os.environ.get("TPP_ADB", ""),
    "/mnt/c/Users/Administrator/AppData/Local/Microsoft/WinGet/Packages/Google.PlatformTools_Microsoft.Winget.Source_8wekyb3d8bbwe/platform-tools/adb.exe",
    "adb.exe",
    "adb",
]

# MuMu/雷电/夜神常见 adb 端口
COMMON_PORTS = [16384, 16416, 7555, 5555, 5554, 62001, 21503, 62025]

BOUNDS_RE = re.compile(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]")


@dataclass
class Node:
    cls: str
    text: str
    desc: str
    rid: str
    bounds: tuple  # (x1,y1,x2,y2)
    clickable: bool

    @property
    def cx(self) -> int:
        return (self.bounds[0] + self.bounds[2]) // 2

    @property
    def cy(self) -> int:
        return (self.bounds[1] + self.bounds[3]) // 2


def _find_adb() -> str:
    for c in _DEFAULT_ADB_CANDIDATES:
        if not c:
            continue
        if c in ("adb", "adb.exe"):
            return c
        if os.path.exists(c):
            return c
    return "adb"


def _attr(tag: str, name: str) -> str:
    m = re.search(rf'{name}="([^"]*)"', tag)
    return m.group(1) if m else ""


def _parse_node(tag: str) -> Node | None:
    b = BOUNDS_RE.search(_attr(tag, "bounds"))
    if not b:
        return None
    x1, y1, x2, y2 = (int(b.group(i)) for i in range(1, 5))
    return Node(
        cls=_attr(tag, "class"),
        text=_attr(tag, "text"),
        desc=_attr(tag, "content-desc"),
        rid=_attr(tag, "resource-id"),
        bounds=(x1, y1, x2, y2),
        clickable=_attr(tag, "clickable") == "true",
    )


class Adb:
    def __init__(self, adb_path: str | None = None, serial: str | None = None):
        self.adb = adb_path or _find_adb()
        self.serial = serial or ""

    def _base(self) -> list[str]:
        return [self.adb] + (["-s", self.serial] if self.serial else [])

    def run(self, *args, timeout: float = 15, binary: bool = False):
        cp = subprocess.run(self._base() + list(args), capture_output=True, timeout=timeout)
        if binary:
            return cp.stdout
        return cp.stdout.decode("utf-8", "ignore").replace("\r", "")

    # ---- 连接/设备 ----
    def connect(self, hostport: str) -> str:
        return self.run("connect", hostport, timeout=10)

    def list_devices(self) -> list[str]:
        out = self.run("devices")
        return [ln.split("\t")[0] for ln in out.splitlines() if ln.endswith("\tdevice")]

    def ensure_device(self, ports=COMMON_PORTS, prefer_real: bool = True) -> str:
        """选当前设备。默认优先 USB 真机(风控低)，无真机再回退模拟器。"""
        devs = self.list_devices()
        if not devs:
            for p in ports:
                try:
                    self.connect(f"127.0.0.1:{p}")
                except Exception:
                    pass
            devs = self.list_devices()
        if not devs:
            raise RuntimeError("未发现在线设备：真机请开USB调试并授权，模拟器请确认已启动")
        if prefer_real:  # 真机 = 非 127.0.0.1/emulator 的序列号
            reals = [d for d in devs if not (d.startswith("127.0.0.1") or d.startswith("emulator"))]
            if reals:
                self.serial = reals[0]
                return self.serial
        for prefer in ("127.0.0.1:16384", "emulator-5554"):
            if prefer in devs:
                self.serial = prefer
                return self.serial
        self.serial = devs[0]
        return self.serial

    # ---- 操作 ----
    def tap(self, x: float, y: float) -> None:
        self.run("shell", "input", "tap", str(int(x)), str(int(y)))

    def swipe(self, x1, y1, x2, y2, ms: int = 300) -> None:
        self.run("shell", "input", "swipe", str(int(x1)), str(int(y1)), str(int(x2)), str(int(y2)), str(ms))

    def wake(self) -> None:
        self.run("shell", "input", "keyevent", "KEYCODE_WAKEUP")

    def keep_awake(self, on: bool = True) -> None:
        # USB 充电时保持屏幕常亮，防止开票瞬间息屏导致抓取/点击失败
        try:
            self.run("shell", "svc", "power", "stayon", "true" if on else "false")
        except Exception:
            pass

    def current_activity(self) -> str:
        out = self.run("shell", "dumpsys", "window")
        m = re.search(r"mCurrentFocus=Window\{[^}]*\s+(\S+/\S+)\}", out)
        if m:
            return m.group(1)
        m = re.search(r"mFocusedApp=ActivityRecord\{[^}]*\s+(\S+/\S+)", out)
        return m.group(1) if m else ""

    def wait_activity(self, substr: str, timeout: float = 10, poll: float = 0.2) -> bool:
        deadline = time.time() + timeout
        while time.time() < deadline:
            if substr in self.current_activity():
                return True
            time.sleep(poll)
        return False

    # ---- 控件树 ----
    def dump(self) -> str:
        """返回当前界面控件树 XML（uiautomator dump）。"""
        for _ in range(3):
            self.run("shell", "uiautomator", "dump", "/sdcard/ui.xml", timeout=10)
            xml = self.run("shell", "cat", "/sdcard/ui.xml", timeout=10)
            if "<hierarchy" in xml:
                return xml
            time.sleep(0.2)
        return ""

    def nodes(self, xml: str | None = None) -> list[Node]:
        xml = xml if xml is not None else self.dump()
        res = []
        for tag in re.findall(r"<node\b[^>]*>", xml):
            n = _parse_node(tag)
            if n:
                res.append(n)
        return res

    def find(self, xml=None, text=None, desc=None, rid=None, contains=True) -> list[Node]:
        out = []
        for n in self.nodes(xml):
            if text is not None and not (text in n.text if contains else text == n.text):
                continue
            if desc is not None and not (desc in n.desc if contains else desc == n.desc):
                continue
            if rid is not None and rid not in n.rid:
                continue
            out.append(n)
        return out

    def tap_node(self, node: Node) -> None:
        self.tap(node.cx, node.cy)

    # ---- 截图 ----
    def screenshot(self, local_path: str) -> bool:
        try:
            self.run("shell", "screencap", "-p", "/sdcard/s.png", timeout=10)
            subprocess.run(self._base() + ["pull", "/sdcard/s.png", local_path],
                           capture_output=True, timeout=15)
            return os.path.exists(local_path)
        except Exception as e:
            log.debug("截图失败: %s", e)
            return False
