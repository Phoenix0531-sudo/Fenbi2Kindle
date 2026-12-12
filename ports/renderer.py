from typing import Protocol


class Renderer(Protocol):
    def page(self) -> bytes: ...
