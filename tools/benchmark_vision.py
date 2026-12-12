import argparse
import time
import tomllib
from pathlib import Path

from PIL import Image

from adapters.vision.multimodal import Vision


def main():
    parser = argparse.ArgumentParser(description="使用本地网关度量单张练习截图识别延迟")
    parser.add_argument("image", type=Path)
    args = parser.parse_args()
    cfg = tomllib.loads(Path("config.toml").read_text("utf8"))["vision"]
    cfg.setdefault("token", "sk-local")
    start = time.monotonic()
    with Image.open(args.image) as image:
        items = Vision(cfg, {}).questions(image.convert("RGB"))
    print(f"识别 {len(items)} 道完整题，用时 {time.monotonic() - start:.2f} 秒")


if __name__ == "__main__":
    main()
