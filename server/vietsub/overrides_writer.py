"""Ghi file glossary ghi đè và danh sách cho phép theo yêu cầu (design D29, D30).

Không dump lại YAML: sửa văn bản tại đúng vị trí node (`yaml.compose` cho mark), nên mọi comment,
thứ tự và cách viết của các dòng khác giữ nguyên. Trước khi ghi đè có bản sao `.bak`; sau khi ghi
đọc lại bằng `load_overrides` để kiểm tra, lỗi thì khôi phục.
"""

from __future__ import annotations

import datetime as dt
import json
import shutil
from collections.abc import Callable, Sequence
from pathlib import Path

import yaml

from vietsub.cache import atomic_write_text
from vietsub.glossary import OverridesError, load_overrides
from vietsub.models import GlossaryTerm
from vietsub.validate import AllowlistError, forms_overlap, load_allowlist

_NULL_TAG = "tag:yaml.org,2002:null"

OVERRIDES_SECTION = "# --- Thêm từ bảng Kiểm tra ({date})"
ALLOWLIST_HEADER = (
    "# Từ tiếng Anh được phép giữ trong câu VI và nghĩa glossary — dùng chung cho mọi video\n"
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


def _entry_text(term: GlossaryTerm | str) -> str:
    if isinstance(term, str):
        return f"{format_scalar(term, as_key=True)}: ~"
    key = format_scalar(term.en, as_key=True)
    if term.aliases:
        aliases = ", ".join(json.dumps(_one_line(a), ensure_ascii=False) for a in term.aliases)
        return f"{key}: {{vi: {json.dumps(_one_line(term.vi), ensure_ascii=False)}, aliases: [{aliases}]}}"
    return f"{key}: {format_scalar(term.vi)}"


def _value_end(text: str, node: yaml.Node) -> int:
    """Vị trí cuối nội dung của node (bỏ dòng trống/khoảng trắng mà mark tính thêm)."""
    end = node.end_mark.index
    while end > node.start_mark.index and text[end - 1] in " \t\r\n":
        end -= 1
    return end


def _plan_edits(
    path: Path, text: str, terms: Sequence[GlossaryTerm], exclude: Sequence[str]
) -> tuple[list[tuple[int, int, str]], list[str]]:
    """(sửa tại chỗ `(start, end, thay_bằng)`, dòng mục mới thêm cuối file)."""
    root = yaml.compose(text, Loader=yaml.SafeLoader) if text.strip() else None
    existing: dict[str, tuple[yaml.Node, yaml.Node]] = {}
    if isinstance(root, yaml.MappingNode):
        for key_node, value_node in root.value:
            existing[str(key_node.value).strip().lower()] = (key_node, value_node)

    edits: list[tuple[int, int, str]] = []
    new_lines: list[str] = []
    for term in terms:
        found = existing.get(term.en.strip().lower())
        if found is None:
            new_lines.append(_entry_text(term))
            continue
        _, value = found
        if isinstance(value, yaml.MappingNode):
            vi_node = next(v for k, v in value.value if str(k.value) == "vi")
            edits.append((vi_node.start_mark.index, _value_end(text, vi_node), format_scalar(term.vi)))
        else:  # chuỗi hoặc `~`
            edits.append((value.start_mark.index, _value_end(text, value), format_scalar(term.vi)))
    for word in exclude:
        found = existing.get(word.strip().lower())
        if found is None:
            new_lines.append(_entry_text(word))
            continue
        key, value = found
        if isinstance(value, yaml.ScalarNode) and value.tag == _NULL_TAG:
            continue  # đã loại trừ
        if isinstance(value, yaml.MappingNode):
            colon = text.index(":", key.end_mark.index)
            edits.append((colon + 1, _value_end(text, value), " ~"))
        else:
            edits.append((value.start_mark.index, _value_end(text, value), "~"))
    return edits, new_lines


def apply_override_edits(
    path: Path,
    terms: Sequence[GlossaryTerm] = (),
    exclude: Sequence[str] = (),
    *,
    today: dt.date | None = None,
) -> None:
    """Ghi nghĩa (`terms`) và từ loại trừ (`exclude`) vào file ghi đè (D30).

    Mục đã có (so khoá chữ thường) sửa tại chỗ; mục mới thêm cuối file dưới comment theo ngày.
    File đang sai cú pháp → `OverridesError`, không ghi gì, không tạo `.bak`.
    """
    keys = [t.en.strip().lower() for t in terms] + [w.strip().lower() for w in exclude]
    if len(set(keys)) != len(keys):
        raise ValueError("Một thuật ngữ xuất hiện nhiều lần trong cùng yêu cầu")
    if any(not t.vi.strip() for t in terms) or any(not k for k in keys):
        raise ValueError("Thuật ngữ và nghĩa không được rỗng")

    load_overrides(path)  # kiểm tra cú pháp/cấu trúc trước khi đụng vào file
    old = path.read_text(encoding="utf-8") if path.exists() else ""
    edits, new_lines = _plan_edits(path, old, terms, exclude)

    text = old
    for start, end, repl in sorted(edits, reverse=True):  # từ cuối lên để mark không lệch
        text = text[:start] + repl + text[end:]
    if new_lines:
        section = OVERRIDES_SECTION.format(date=(today or dt.date.today()).isoformat())
        if text and not text.endswith("\n"):
            text += "\n"
        if section not in text.splitlines():
            text += ("\n" if text.strip() else "") + section + "\n"
        text += "\n".join(new_lines) + "\n"
    if text == old:
        return

    backup = path.with_name(path.name + ".bak")
    if path.exists():
        shutil.copy2(path, backup)
    atomic_write_text(path, text)
    try:
        result = load_overrides(path)
        got = {t.en.lower(): t.vi for t in result.terms}
        banned = {e.lower() for e in result.excluded}
        for t in terms:
            if got.get(t.en.strip().lower()) != _one_line(t.vi):
                raise OverridesError(path, f"đọc lại không thấy nghĩa mới của {t.en!r}", None, None)
        for w in exclude:
            if w.strip().lower() not in banned:
                raise OverridesError(path, f"đọc lại không thấy loại trừ {w!r}", None, None)
    except Exception:
        if old or backup.exists():
            atomic_write_text(path, old)
        else:
            path.unlink(missing_ok=True)
        raise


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


# ---------------------------------------------------------------------------
# Gỡ từ khỏi danh sách cho phép / mục `từ: ~` khỏi file ghi đè (D45)
# ---------------------------------------------------------------------------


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


def remove_excluded(path: Path, words: Sequence[str]) -> list[str]:
    """Gỡ khỏi file ghi đè các mục `từ: ~` khớp một trong `words` (so `_forms`). Mục có nghĩa
    (chuỗi hoặc `{vi, aliases}`) không bị đụng tới. Xoá trọn dòng của cặp khoá/giá trị (D45).

    Trả các từ đã gỡ (như viết trong file). Không có gì để gỡ → không ghi, không tạo `.bak`.
    File sai cú pháp → `OverridesError`, không ghi."""
    targets = [_norm(w) for w in words if w.strip()]
    load_overrides(path)
    if not targets or not path.exists():
        return []
    old = path.read_text(encoding="utf-8")
    root = yaml.compose(old, Loader=yaml.SafeLoader)
    if not isinstance(root, yaml.MappingNode):
        return []
    if root.flow_style:
        m = root.start_mark
        raise OverridesError(path, "chỉ gỡ được mục khi mỗi dòng một mục `từ: ~`", m.line + 1,
                             m.column + 1)
    removed: list[str] = []
    spans: list[tuple[int, int]] = []
    for key, value in root.value:
        if not (isinstance(value, yaml.ScalarNode) and value.tag == _NULL_TAG):
            continue
        en = " ".join(str(key.value).split())
        if any(forms_overlap(_norm(en), t) for t in targets):
            removed.append(en)
            spans.append(_line_span(old, key.start_mark.index, _value_end(old, value)))
    if not spans:
        return []

    def check() -> None:
        left = {e.lower() for e in load_overrides(path).excluded}
        if any(w.lower() in left for w in removed):
            raise OverridesError(path, "đọc lại vẫn thấy mục vừa gỡ", None, None)

    _write_checked(path, old, _cut(old, spans), check)
    return removed


def snapshot(path: Path) -> str | None:
    """Nội dung hiện tại của file (`None` khi chưa có) để `restore` khi bước sau lỗi (D45)."""
    return path.read_text(encoding="utf-8") if path.exists() else None


def restore(path: Path, old: str | None) -> None:
    if old is None:
        path.unlink(missing_ok=True)
    else:
        atomic_write_text(path, old)
