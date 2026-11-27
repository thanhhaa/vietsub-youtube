"""Ghi file danh sách từ tiếng Anh được phép theo yêu cầu (design D29, D30, D45).

Không dump lại YAML: sửa văn bản tại đúng vị trí node (`yaml.compose` cho mark), nên mọi comment,
thứ tự và cách viết của các dòng khác giữ nguyên. Trước khi ghi đè có bản sao `.bak`; sau khi ghi
đọc lại bằng `load_allowlist` để kiểm tra, lỗi thì khôi phục.
"""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable, Sequence
from pathlib import Path

import yaml

from vietsub.cache import atomic_write_text
from vietsub.validate import AllowlistError, forms_overlap, load_allowlist

ALLOWLIST_HEADER = (
    "# Từ tiếng Anh được phép giữ trong câu VI — dùng chung cho mọi video\n"
    "# (vietsub, design D29). Mỗi dòng một mục `- từ`; sửa tay được.\n"
)


def _one_line(value: str) -> str:
    return " ".join(value.split())


def format_scalar(value: str, *, as_key: bool = False, in_list: bool = False) -> str:
    """Scalar một dòng: plain nếu YAML đọc lại đúng chuỗi, ngược lại double-quoted (D30)."""
    v = _one_line(value)
    if as_key:
        probe, expect = f"{v}: x", {v: "x"}
    elif in_list:
        probe, expect = f"- {v}", [v]
    else:
        probe, expect = f"k: {v}", {"k": v}
    try:
        if v and yaml.safe_load(probe) == expect:
            return v
    except yaml.YAMLError:
        pass
    return json.dumps(v, ensure_ascii=False)


def _value_end(text: str, node: yaml.Node) -> int:
    """Vị trí cuối nội dung của node (bỏ dòng trống/khoảng trắng mà mark tính thêm)."""
    end = node.end_mark.index
    while end > node.start_mark.index and text[end - 1] in " \t\r\n":
        end -= 1
    return end


def add_allowed_word(path: Path, word: str) -> bool:
    """Nối `- <từ>` vào danh sách cho phép (D29). Trả `False` khi từ đã có (không phân biệt
    hoa thường). File chưa có → tạo kèm comment đầu. File hỏng → `AllowlistError`, không ghi."""
    w = _one_line(word)
    if not w:
        raise ValueError("Từ không được rỗng")
    if w.lower() in load_allowlist(path):
        return False
    text = path.read_text(encoding="utf-8") if path.exists() else ALLOWLIST_HEADER
    if text and not text.endswith("\n"):
        text += "\n"
    atomic_write_text(path, text + f"- {format_scalar(w, in_list=True)}\n")
    return True


def _line_span(text: str, start: int, end: int) -> tuple[int, int]:
    """Trọn các dòng chứa đoạn `[start, end)`: từ đầu dòng tới hết `\n` (gồm comment cuối dòng)."""
    begin = text.rfind("\n", 0, start) + 1
    stop = text.find("\n", end)
    return begin, (len(text) if stop < 0 else stop + 1)


def _cut(text: str, spans: Sequence[tuple[int, int]]) -> str:
    for begin, stop in sorted(spans, reverse=True):  # từ cuối lên để vị trí không lệch
        text = text[:begin] + text[stop:]
    return text


def _norm(word: str) -> str:
    return " ".join(word.split()).lower()


def _write_checked(path: Path, old: str, new: str, check: Callable[[], None]) -> None:
    """Chép `.bak`, ghi nguyên tử, đọc lại bằng `check`; lỗi thì khôi phục bản cũ rồi raise."""
    shutil.copy2(path, path.with_name(path.name + ".bak"))
    atomic_write_text(path, new)
    try:
        check()
    except Exception:
        atomic_write_text(path, old)
        raise


def remove_allowed_words(path: Path, words: Sequence[str]) -> list[str]:
    """Gỡ khỏi danh sách cho phép mọi phần tử khớp một trong `words` (so `_forms`: hoa thường,
    số nhiều, sở hữu). Xoá trọn dòng của phần tử, giữ mọi dòng khác và comment (D45).

    Trả các từ đã gỡ (chữ thường). Không có gì để gỡ → không ghi, không tạo `.bak`.
    File sai cú pháp → `AllowlistError`, không ghi."""
    targets = [_norm(w) for w in words if w.strip()]
    load_allowlist(path)  # kiểm tra cú pháp/cấu trúc trước khi đụng vào file
    if not targets or not path.exists():
        return []
    old = path.read_text(encoding="utf-8")
    root = yaml.compose(old, Loader=yaml.SafeLoader)
    if not isinstance(root, yaml.SequenceNode):  # file rỗng
        return []
    if root.flow_style:
        m = root.start_mark
        raise AllowlistError(path, "chỉ gỡ được từ khi mỗi dòng một mục `- từ`", m.line + 1,
                             m.column + 1)
    removed: list[str] = []
    spans: list[tuple[int, int]] = []
    for node in root.value:
        value = _norm(str(node.value))
        if any(forms_overlap(value, t) for t in targets):
            removed.append(value)
            spans.append(_line_span(old, node.start_mark.index, _value_end(old, node)))
    if not spans:
        return []

    def check() -> None:
        left = load_allowlist(path)
        if any(w in left for w in removed):
            raise AllowlistError(path, "đọc lại vẫn thấy từ vừa gỡ", None, None)

    _write_checked(path, old, _cut(old, spans), check)
    return removed
