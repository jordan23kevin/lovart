# utils.py — 工具函数
# selector 加载、文件操作、字符串保护

import json
import hashlib
from pathlib import Path


def load_selectors(path: str = None) -> dict:
    """加载 selector 配置"""
    if path is None:
        path = str(Path(__file__).parent / "selectors" / "selectors.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_config(path: str = None) -> dict:
    """加载系统配置"""
    if path is None:
        path = str(Path(__file__).parent / "config.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def safe_text(s: str) -> str:
    """工业级字符串保护，防止编码损坏"""
    if s is None:
        return ""
    return s.encode("utf-8").decode("utf-8")


def compute_md5(path: str) -> str:
    return hashlib.md5(Path(path).read_bytes()).hexdigest()


def read_json(path: str) -> dict:
    p = Path(path)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def write_json(path: str, data: dict):
    Path(path).write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )


def list_images(directory: str):
    exts = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
    return sorted([
        f for f in Path(directory).iterdir()
        if f.suffix.lower() in exts
    ])


def clean_prompt(text: str) -> str:
    """清理 markdown 提示词"""
    import re
    text = re.sub(r"^#{1,6}\s+", "", text, flags=re.MULTILINE)
    text = re.sub(r"\*{1,2}(.+?)\*{1,2}", r"\1", text)
    text = re.sub(r"(.+?)", r"\1", text)
    return text.strip()