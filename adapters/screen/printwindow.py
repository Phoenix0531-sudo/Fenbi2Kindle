import ctypes as c
from ctypes import wintypes as w
import time
from PIL import Image

u, g, k = c.windll.user32, c.windll.gdi32, c.windll.kernel32
u.SetProcessDPIAware()


def bind(lib, name, result, *args):
    fn = getattr(lib, name)
    fn.restype, fn.argtypes = result, args
    return fn


ptr = c.c_void_p
find = bind(u, 'FindWindowW', ptr, w.LPCWSTR, w.LPCWSTR)
get_dc = bind(u, 'GetDC', ptr, ptr)
release = bind(u, 'ReleaseDC', c.c_int, ptr, ptr)
compatible = bind(g, 'CreateCompatibleDC', ptr, ptr)
dib = bind(g, 'CreateDIBSection', ptr, ptr, ptr, w.UINT, c.POINTER(ptr), ptr, w.DWORD)
select = bind(g, 'SelectObject', ptr, ptr, ptr)
delete = bind(g, 'DeleteObject', w.BOOL, ptr)
delete_dc = bind(g, 'DeleteDC', w.BOOL, ptr)
print_window = bind(u, 'PrintWindow', w.BOOL, ptr, ptr, w.UINT)


class Window:
    def __init__(self, layout):
        self.layout = layout

    def rect(self, hwnd):
        r = w.RECT()
        if not u.GetWindowRect(hwnd, c.byref(r)):
            raise ValueError('窗口尺寸异常')
        return [r.left, r.top, r.right, r.bottom]

    def ready(self, foreground=False):
        hwnd = find(None, self.layout['title'])
        if not hwnd:
            raise ValueError('请先打开粉笔客户端')
        if self.rect(hwnd) != self.layout['rect'] or u.IsIconic(hwnd):
            u.ShowWindow(hwnd, 3)
            time.sleep(.5)
            if self.rect(hwnd) != self.layout['rect'] or u.IsIconic(hwnd):
                raise ValueError('窗口尺寸异常')
        if foreground and u.GetForegroundWindow() != hwnd:
            other = u.GetWindowThreadProcessId(u.GetForegroundWindow(), None)
            thread = k.GetCurrentThreadId()
            attached = u.AttachThreadInput(thread, other, True)
            try:
                u.SetForegroundWindow(hwnd)
            finally:
                if attached:
                    u.AttachThreadInput(thread, other, False)
            if u.GetForegroundWindow() != hwnd:
                raise ValueError('请切回粉笔')
        return hwnd

    def capture(self):
        hwnd = self.ready()
        left, top, right, bottom = self.rect(hwnd)
        width, height = right-left, bottom-top
        header = (w.DWORD * 10)(40, width, (-height) & 0xffffffff, (32 << 16) | 1)
        for _ in range(3):
            dc = get_dc(hwnd)
            mem = compatible(dc)
            bits = ptr()
            bmp = dib(dc, header, 0, c.byref(bits), None, 0)
            old = select(mem, bmp) if bmp else None
            try:
                if old and bits and print_window(hwnd, mem, 2):
                    g.GdiFlush()
                    img = Image.frombytes('RGB', (width, height), c.string_at(bits, width*height*4), 'raw', 'BGRX')
                    if img.getbbox():
                        return img
            finally:
                if old:
                    select(mem, old)
                delete(bmp)
                delete_dc(mem)
                release(hwnd, dc)
            time.sleep(.15)
        raise ValueError('CAPTURE_FAILED')

    def card_closed(self, frame):
        rgb = frame.getpixel(tuple(self.layout['card_probe']))
        return all(abs(a-b) <= 5 for a,b in zip(rgb, (144,163,187)))

    def first_active(self, frame, total):
        x, y = self.layout['cell']
        radius, step = self.layout['radius'], self.layout['step']
        active = []
        for n in range(total):
            cx = x + n * step
            if cx + radius >= frame.width:
                return False
            patch = frame.crop((cx-radius, y-radius, cx+radius, y+radius))
            hits = sum(count for count, rgb in patch.getcolors(patch.width*patch.height)
                       if all(abs(a-b) <= 32 for a,b in zip(rgb, (75,123,245))))
            if hits >= radius:
                active.append(n+1)
        return active == [1]
