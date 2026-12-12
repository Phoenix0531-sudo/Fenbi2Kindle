import ctypes as c
import time
from ctypes import wintypes as w

from PIL import Image

u, g, k = c.windll.user32, c.windll.gdi32, c.windll.kernel32
u.SetProcessDPIAware()


def bind(lib, name, result, *args):
    fn = getattr(lib, name)
    fn.restype, fn.argtypes = result, args
    return fn


ptr = c.c_void_p
find = bind(u, "FindWindowW", ptr, w.LPCWSTR, w.LPCWSTR)
get_dc = bind(u, "GetDC", ptr, ptr)
release = bind(u, "ReleaseDC", c.c_int, ptr, ptr)
compatible = bind(g, "CreateCompatibleDC", ptr, ptr)
dib = bind(g, "CreateDIBSection", ptr, ptr, ptr, w.UINT, c.POINTER(ptr), ptr, w.DWORD)
select = bind(g, "SelectObject", ptr, ptr, ptr)
delete = bind(g, "DeleteObject", w.BOOL, ptr)
delete_dc = bind(g, "DeleteDC", w.BOOL, ptr)
print_window = bind(u, "PrintWindow", w.BOOL, ptr, ptr, w.UINT)


class Window:
    def __init__(self, layout):
        self.layout = layout

    def rect(self, hwnd):
        r = w.RECT()
        if not u.GetWindowRect(hwnd, c.byref(r)):
            raise ValueError("窗口尺寸异常")
        return [r.left, r.top, r.right, r.bottom]

    def ready(self, foreground=False):
        hwnd = find(None, self.layout["title"])
        if not hwnd:
            raise ValueError("请先打开粉笔客户端")
        if self.rect(hwnd) != self.layout["rect"] or u.IsIconic(hwnd):
            u.ShowWindow(hwnd, 3)
            time.sleep(0.5)
            if self.rect(hwnd) != self.layout["rect"] or u.IsIconic(hwnd):
                raise ValueError("窗口尺寸异常")
        if foreground and not u.IsWindowEnabled(hwnd):
            raise ValueError("粉笔有待处理的对话框，请关闭后重试")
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
                raise ValueError("请切回粉笔")
        return hwnd

    def capture(self):
        hwnd = self.ready()
        left, top, right, bottom = self.rect(hwnd)
        width, height = right - left, bottom - top
        header = (w.DWORD * 10)(40, width, (-height) & 0xFFFFFFFF, (32 << 16) | 1)
        for _ in range(3):
            dc = get_dc(hwnd)
            mem = compatible(dc)
            bits = ptr()
            bmp = dib(dc, header, 0, c.byref(bits), None, 0)
            old = select(mem, bmp) if bmp else None
            try:
                if old and bits and print_window(hwnd, mem, 2):
                    g.GdiFlush()
                    img = Image.frombytes(
                        "RGB",
                        (width, height),
                        c.string_at(bits, width * height * 4),
                        "raw",
                        "BGRX",
                    )
                    if img.getbbox():
                        return img
            finally:
                if old:
                    select(mem, old)
                delete(bmp)
                delete_dc(mem)
                release(hwnd, dc)
            time.sleep(0.15)
        raise ValueError("CAPTURE_FAILED")

    def card_closed(self, frame):
        rgb = frame.getpixel(tuple(self.layout["card_probe"]))
        return all(abs(a - b) <= 5 for a, b in zip(rgb, (144, 163, 187)))

    def question_strips(self, first):
        import itertools

        from PIL import Image

        box = self.layout["question_view"]
        part = first.crop(box)
        height = part.height

        # Locate overlap using rows containing ink, avoiding white margins.
        def signatures(img):
            width = img.width // 2
            return [
                hash(img.crop((0, y, width, y + 1)).tobytes())
                for y in range(img.height)
            ]

        def overlap(old, new):
            matches = []
            for dy in range(1, height - 20):
                indices = range(0, height - dy, 7)
                hits = sum(old[y + dy] == new[y] for y in indices)
                score = hits / len(indices)
                if score >= 0.84 and len(set(new[: height - dy : 7])) >= 8:
                    matches.append((score, dy))
            matches.sort(reverse=True)
            if matches and (len(matches) == 1 or matches[0][0] - matches[1][0] > 0.025):
                return matches[0][1]
            return None

        def split(image):
            probe = self.layout["separator_x"]
            gaps = [
                image.getpixel((probe, y)) == (248, 249, 253)
                for y in range(image.height)
            ]
            start = 0
            for gap, rows in itertools.groupby(enumerate(gaps), lambda t: t[1]):
                rows = list(rows)
                if gap and len(rows) >= 6:
                    end = rows[0][0]
                    if end - start > 70:
                        yield image.crop((0, start, image.width, end))
                    start = rows[-1][0] + 1
            return start

        old = signatures(part)

        def stream():
            nonlocal part, old
            accumulated = part
            while True:
                chunks = split(accumulated)
                while True:
                    try:
                        yield next(chunks)
                    except StopIteration as stop:
                        tail = accumulated.crop(
                            (0, stop.value, part.width, accumulated.height)
                        )
                        break
                frame = yield None
                new = frame.crop(box)
                rows = signatures(new)
                if rows == old:
                    if tail.height > 70:
                        yield tail
                    return
                dy = overlap(old, rows)
                if dy is None:
                    raise ValueError("截图重叠区对齐失败，请重试")
                accumulated = Image.new("RGB", (part.width, tail.height + dy))
                accumulated.paste(tail)
                accumulated.paste(
                    new.crop((0, height - dy, part.width, height)), (0, tail.height)
                )
                old = rows

        return stream()

    def heading_region(self, frame):
        left, top, right, bottom = self.layout["heading_scan"]
        for y in range(top + 1, bottom):
            if frame.getpixel((left, y - 1)) == (248, 249, 253) and frame.getpixel(
                (left, y)
            ) == (255, 255, 255):
                return (left, y, right, min(bottom, y + self.layout["heading_height"]))
        return tuple(self.layout["heading"])

    def question_region(self, frame):
        left, _, right, bottom = self.layout["question_view"]
        probe, top, _, _ = self.heading_region(frame)
        for y in range(top + self.layout["heading_height"], bottom):
            if frame.getpixel((probe, y)) == (248, 249, 253):
                bottom = y
                break
        return frame.crop((left, top, right, bottom))

    def option_centers(self, frame):
        from itertools import groupby

        left, right = self.layout["option_edges"]
        top = self.heading_region(frame)[1]
        height = self.question_region(frame).height
        colors = {(233, 238, 247), (71, 117, 254)}
        rows = [
            y
            for y in range(top + self.layout["heading_height"], top + height)
            if frame.getpixel((left, y)) in colors
            and frame.getpixel((right, y)) in colors
        ]
        centers = []
        for _, run in groupby(enumerate(rows), lambda pair: pair[1] - pair[0]):
            band = [y for _, y in run]
            centers.append(band[len(band) // 2])
        if len(centers) != 4:
            raise ValueError("未定位到四个选项圆标，已停止同步")
        return centers

    def option_point(self, frame, choice):
        left, right = self.layout["option_edges"]
        return ((left + right) // 2, self.option_centers(frame)["ABCD".index(choice)])

    def confirmed_click(self, before, after, choice):
        try:
            centers = self.option_centers(before)
            if centers != self.option_centers(after):
                return False
        except ValueError:
            return False
        left, top, right, _ = self.layout["question_view"]
        top = self.heading_region(before)[1]
        edge, end = self.layout["option_edges"]
        stem = (left, top, right, centers[0] - (end - edge) // 2 - 1)
        if stem[3] <= top or before.crop(stem).tobytes() != after.crop(stem).tobytes():
            return False
        selected = [
            letter
            for letter, y in zip("ABCD", centers)
            if after.getpixel((edge, y)) == after.getpixel((end, y)) == (71, 117, 254)
        ]
        return selected == [choice]

    def practice_questions(self, total):
        from adapters.screen.report_accessibility import read_practice

        return read_practice(self, total)

    def selected_option(self, frame):
        left, right = self.layout["option_edges"]
        selected = [
            c
            for c, y in zip("ABCD", self.option_centers(frame))
            if frame.getpixel((left, y)) == frame.getpixel((right, y)) == (71, 117, 254)
        ]
        if len(selected) > 1:
            raise ValueError("当前题出现多个选中标记")
        return selected[0] if selected else None

    def report_analyses(self, questions):
        from adapters.screen.report_accessibility import read_report

        return read_report(self, questions)

    def position(self, frame):
        # Compare only stable content, excluding timer, pointer and answer card.
        return frame.crop(self.layout["body"]).tobytes()

    def cards(self, frame, total):
        x, y = self.layout["cell"]
        radius, step = self.layout["radius"], self.layout["step"]
        states = []
        palette = {
            "active": (75, 123, 245),
            "right": (43, 200, 160),
            "wrong": (255, 90, 90),
        }
        for n in range(total):
            cx = x + n * step
            if cx + radius >= frame.width:
                raise ValueError("题量超出当前答题卡可核验范围")
            patch = frame.crop((cx - radius, y - radius, cx + radius, y + radius))
            colors = patch.getcolors(patch.width * patch.height)
            counts = {
                name: sum(
                    count
                    for count, rgb in colors
                    if all(abs(a - b) <= 44 for a, b in zip(rgb, color))
                )
                for name, color in palette.items()
            }
            best = max(counts, key=counts.get)
            states.append(best if counts[best] >= radius else "unknown")
        return states

    def active(self, frame, total):
        indexes = [
            i for i, v in enumerate(self.cards(frame, total), 1) if v == "active"
        ]
        return indexes[0] if len(indexes) == 1 else None
