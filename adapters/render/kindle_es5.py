from pathlib import Path


class KindlePage:
    def __init__(self, path: Path):
        self.content = path.read_bytes()
        if len(self.content) > 30 * 1024:
            raise ValueError("Kindle 页面超过 30 KB")

    def page(self) -> bytes:
        return self.content
