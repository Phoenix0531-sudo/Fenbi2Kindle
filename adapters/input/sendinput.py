import ctypes as c
import time
from ctypes import wintypes as w

from adapters.screen.printwindow import u


class Mouse(c.Structure):
    _fields_ = [
        ("x", w.LONG),
        ("y", w.LONG),
        ("data", w.DWORD),
        ("flags", w.DWORD),
        ("time", w.DWORD),
        ("extra", c.c_size_t),
    ]


class Key(c.Structure):
    _fields_ = [
        ("vk", w.WORD),
        ("scan", w.WORD),
        ("flags", w.DWORD),
        ("time", w.DWORD),
        ("extra", c.c_size_t),
    ]


class Payload(c.Union):
    _fields_ = [("mouse", Mouse), ("key", Key)]


class Event(c.Structure):
    _fields_ = [("kind", w.DWORD), ("payload", Payload)]


def send(events):
    array = (Event * len(events))(*events)
    if u.SendInput(len(events), array, c.sizeof(Event)) != len(events):
        raise ValueError("输入发送失败")


class Inputs:
    wait = staticmethod(time.sleep)

    def __init__(self, window):
        self.window = window

    def click(self, target):
        hwnd = self.window.ready(True)
        x, y = self.window.layout[target] if isinstance(target, str) else target
        l, t, r, b = self.window.rect(hwnd)
        if not (
            type(x) is int and type(y) is int and 0 <= x < r - l and 0 <= y < b - t
        ):
            raise ValueError("识别坐标异常")
        point = w.POINT(l + x, t + y)
        if u.GetAncestor(u.WindowFromPoint(point), 2) != hwnd or not u.SetCursorPos(
            point.x, point.y
        ):
            raise ValueError("请切回粉笔")
        send([Event(0, Payload(mouse=Mouse(flags=f))) for f in (2, 4)])

    def cell(self, number):
        x, y = self.window.layout["cell"]
        self.click((x + (number - 1) * self.window.layout["step"], y))

    def scroll(self, notches):
        hwnd = self.window.ready(True)
        x, y = self.window.layout["scroll_anchor"]
        left, top, _, _ = self.window.rect(hwnd)
        point = w.POINT(left + x, top + y)
        if u.GetAncestor(u.WindowFromPoint(point), 2) != hwnd or not u.SetCursorPos(
            point.x, point.y
        ):
            raise ValueError("请切回粉笔")
        send([Event(0, Payload(mouse=Mouse(data=120 * notches, flags=0x0800)))])

    def key(self, key):
        self.window.ready(True)
        vk = {"HOME": 0x24, "END": 0x23, "ESC": 0x1B}.get(key)
        if vk is None:
            vk = ord(key)
        send([Event(1, Payload(key=Key(vk=vk, flags=f))) for f in (0, 2)])
