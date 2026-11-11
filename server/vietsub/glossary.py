"""Glossary thuật ngữ: file ghi đè (D10), lượt 1 gọi model (D5), trộn và so khớp (D9)."""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel

from vietsub.llm import LLMClient, Message
from vietsub.models import GlossaryEntry, GlossaryLLMResult, GlossaryTerm, Usage

PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
GLOSSARY_PROMPT = PROMPTS_DIR / "glossary.md"


# ---------------------------------------------------------------------------
# File glossary ghi đè (task 3.1)
# ---------------------------------------------------------------------------


class OverridesError(ValueError):
    """File ghi đè sai cú pháp hoặc sai cấu trúc; thông điệp nêu đường dẫn và dòng/cột."""

    def __init__(self, path: Path, message: str, line: int | None, column: int | None) -> None:
        self.path = path
        self.line = line
        self.column = column
        where = f"{path}:{line}:{column}" if line is not None else str(path)
        super().__init__(f"File glossary ghi đè lỗi tại {where}: {message}")


def _fail(path: Path, node: yaml.Node, message: str) -> OverridesError:
    mark = node.start_mark
    return OverridesError(path, message, mark.line + 1, mark.column + 1)


def _scalar(path: Path, node: yaml.Node, what: str) -> str:
    if not isinstance(node, yaml.ScalarNode) or not str(node.value).strip():
        raise _fail(path, node, f"{what} phải là chuỗi không rỗng")
    return str(node.value).strip()


@dataclass
class Overrides:
    """Nội dung file ghi đè: mục thuật ngữ và các từ bị loại (`term: ~`)."""

    terms: list[GlossaryTerm] = field(default_factory=list)
    excluded: list[str] = field(default_factory=list)


_NULL_TAG = "tag:yaml.org,2002:null"


def load_overrides(path: Path) -> Overrides:
    """Đọc file ghi đè. File không tồn tại hoặc rỗng → không có mục nào.

    Ba dạng mục được chấp nhận:
      gradient descent: phương pháp giảm dần độ dốc
      loss: {vi: hàm mất mát, aliases: [loss function]}
      parameter: ~          # không phải thuật ngữ — loại khỏi glossary (phải ghi ~ hoặc null)
    """
    if not path.exists():
        return Overrides()
    try:
        text = path.read_text(encoding="utf-8")
        root = yaml.compose(text, Loader=yaml.SafeLoader)
    except yaml.MarkedYAMLError as exc:
        mark = exc.problem_mark or exc.context_mark
        line = mark.line + 1 if mark else None
        column = mark.column + 1 if mark else None
        raise OverridesError(path, str(exc.problem or exc), line, column) from exc
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        raise OverridesError(path, str(exc), None, None) from exc

    if root is None:
        return Overrides()
    if not isinstance(root, yaml.MappingNode):
        raise _fail(path, root, "gốc file phải là ánh xạ `thuật ngữ: nghĩa`")

    terms: list[GlossaryTerm] = []
    excluded: list[str] = []
    seen: set[str] = set()
    for key_node, value_node in root.value:
        en = _scalar(path, key_node, "thuật ngữ")
        if en.lower() in seen:
            raise _fail(path, key_node, f"thuật ngữ {en!r} bị khai báo trùng")
        seen.add(en.lower())

        if (
            isinstance(value_node, yaml.ScalarNode)
            and value_node.tag == _NULL_TAG
            and str(value_node.value).strip()  # `term:` bỏ trống vẫn là lỗi, chỉ nhận `~`/`null`
        ):
            excluded.append(en)
            continue
        if isinstance(value_node, yaml.ScalarNode):
            terms.append(GlossaryTerm(en=en, vi=_scalar(path, value_node, f"nghĩa của {en!r}")))
            continue
        if not isinstance(value_node, yaml.MappingNode):
            raise _fail(path, value_node, f"nghĩa của {en!r} phải là chuỗi hoặc {{vi, aliases}}")

        vi: str | None = None
        aliases: list[str] = []
        for sub_key, sub_value in value_node.value:
            name = _scalar(path, sub_key, "khoá")
            if name == "vi":
                vi = _scalar(path, sub_value, f"vi của {en!r}")
            elif name == "aliases":
                if not isinstance(sub_value, yaml.SequenceNode):
                    raise _fail(path, sub_value, f"aliases của {en!r} phải là danh sách")
                aliases = [_scalar(path, n, f"alias của {en!r}") for n in sub_value.value]
            else:
                raise _fail(path, sub_key, f"khoá không hợp lệ {name!r} (chỉ có vi, aliases)")
        if vi is None:
            raise _fail(path, value_node, f"thiếu `vi` cho {en!r}")
        terms.append(GlossaryTerm(en=en, vi=vi, aliases=aliases))
    return Overrides(terms=terms, excluded=excluded)


# ---------------------------------------------------------------------------
# Bộ so khớp thuật ngữ (task 3.4, design D9)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TermMatch:
    term: str  # `en` chuẩn của mục glossary
    start: int
    end: int


def _pattern_regex(pattern: str) -> str:
    words = pattern.split()
    body = r"\s+".join(re.escape(w) for w in words)
    return rf"(?<!\w){body}(?:s|es)?(?!\w)"


@lru_cache(maxsize=256)
def _compiled(patterns: tuple[tuple[str, str], ...]) -> list[tuple[str, re.Pattern[str]]]:
    # Mẫu dài trước để "gradient descent" thắng "gradient" khi chồng nhau.
    ordered = sorted(patterns, key=lambda item: len(item[1]), reverse=True)
    return [(term, re.compile(_pattern_regex(p), re.IGNORECASE)) for term, p in ordered]


def _patterns(glossary: Iterable[GlossaryTerm]) -> tuple[tuple[str, str], ...]:
    result: list[tuple[str, str]] = []
    for entry in glossary:
        for p in (entry.en, *entry.aliases):
            if p.strip():
                result.append((entry.en, p.strip()))
    return tuple(result)


def locate_terms(text: str, glossary: Iterable[GlossaryTerm]) -> list[TermMatch]:
    """Mọi lần xuất hiện (không chồng nhau, ưu tiên mẫu dài) theo vị trí trong `text`."""
    taken: list[tuple[int, int]] = []
    matches: list[TermMatch] = []
    for term, regex in _compiled(_patterns(glossary)):
        for m in regex.finditer(text):
            if any(m.start() < e and s < m.end() for s, e in taken):
                continue
            taken.append((m.start(), m.end()))
            matches.append(TermMatch(term, m.start(), m.end()))
    matches.sort(key=lambda m: m.start)
    return matches


def find_terms(text: str, glossary: Iterable[GlossaryTerm]) -> list[str]:
    """Tập thuật ngữ (theo `en` chuẩn) có trong `text`, không trùng, theo vị trí xuất hiện.

    Không phân biệt hoa thường, theo ranh giới từ, tính aliases và số nhiều `s`/`es`
    của từ cuối. Dùng chung cho câu EN và câu VI.
    """
    seen: dict[str, None] = {}
    for match in locate_terms(text, glossary):
        seen.setdefault(match.term, None)
    return list(seen)


# ---------------------------------------------------------------------------
# Trộn glossary (task 3.3)
# ---------------------------------------------------------------------------


def merge_glossary(
    llm_terms: Iterable[GlossaryTerm],
    overrides: Iterable[GlossaryTerm],
    texts: Iterable[str] | None = None,
    excluded: Iterable[str] = (),
) -> list[GlossaryEntry]:
    """Trộn glossary của model với ghi đè; ghi đè thắng (so khoá chữ thường).

    Mục ghi đè không có trong kết quả model chỉ được thêm khi xuất hiện trong `texts`
    (transcript EN của video); `texts=None` → thêm mọi mục ghi đè.
    Từ trong `excluded` (mục `term: ~`) bị loại khỏi kết quả, kể cả khi model tạo ra.
    """
    banned = {e.lower() for e in excluded}

    def is_banned(en: str) -> bool:
        key = en.lower()
        return any(key == b or _is_plural_of(key, b) or _is_plural_of(b, key) for b in banned)

    llm_terms = [t for t in llm_terms if not is_banned(t.en)]
    override_map = {o.en.lower(): o for o in overrides}
    result: list[GlossaryEntry] = []
    seen: set[str] = set()

    for term in llm_terms:
        key = term.en.lower()
        if key in seen:
            continue
        seen.add(key)
        chosen = override_map.get(key)
        if chosen is not None:
            result.append(GlossaryEntry(**chosen.model_dump(), source="override"))
        else:
            result.append(GlossaryEntry(**term.model_dump(), source="llm"))

    extra = [o for key, o in override_map.items() if key not in seen]
    if extra and texts is not None:
        corpus = "\n".join(texts)
        present = set(find_terms(corpus, extra))
        extra = [o for o in extra if o.en in present]
    result.extend(GlossaryEntry(**o.model_dump(), source="override") for o in extra)
    return clean_aliases(result)


def _is_plural_of(word: str, base: str) -> bool:
    return word in (base + "s", base + "es")


def clean_aliases(entries: list[GlossaryEntry]) -> list[GlossaryEntry]:
    """Bỏ alias thừa hoặc chồng chéo (so chữ thường), giữ nguyên thứ tự mục.

    Bỏ alias: trùng `en` của chính nó hoặc chỉ là số nhiều của `en` (bộ so khớp đã tự nhận);
    trùng `en` (hoặc số nhiều của `en`) của mục khác; đã được mục khác nhận trước.
    Mục `override` được nhận alias trước mục `llm`.
    """
    own = {e.en.lower() for e in entries}
    claimed: set[str] = set()
    cleaned: dict[int, list[str]] = {}
    order = sorted(range(len(entries)), key=lambda i: entries[i].source != "override")
    for i in order:
        entry = entries[i]
        base = entry.en.lower()
        kept: list[str] = []
        for alias in entry.aliases:
            a = alias.strip().lower()
            if not a or a == base or _is_plural_of(a, base):
                continue
            if a in own or any(_is_plural_of(a, other) for other in own):
                continue
            if a in claimed or any(_is_plural_of(a, c) or _is_plural_of(c, a) for c in claimed):
                continue
            claimed.add(a)
            kept.append(alias.strip())
        cleaned[i] = kept
    return [e.model_copy(update={"aliases": cleaned[i]}) for i, e in enumerate(entries)]


# ---------------------------------------------------------------------------
# Lượt 1: tạo glossary bằng model (task 3.2, design D5)
# ---------------------------------------------------------------------------


class _TermOut(BaseModel):
    en: str
    vi: str
    aliases: list[str]


class GlossaryOut(BaseModel):
    """Schema Structured Outputs của lượt 1."""

    summary: str
    terms: list[_TermOut]


def glossary_prompt_text() -> str:
    return GLOSSARY_PROMPT.read_text(encoding="utf-8")


def build_glossary_messages(
    transcript: str,
    overrides: list[GlossaryTerm],
    title: str | None = None,
    excluded: list[str] | None = None,
) -> list[Message]:
    if overrides:
        fixed = "\n".join(f"- {o.en} — {o.vi}" for o in overrides)
    else:
        fixed = "(không có)"
    header = f"Tiêu đề video: {title}\n\n" if title else ""
    banned = ", ".join(excluded) if excluded else "(không có)"
    user = (
        f"{header}## Thuật ngữ đã chốt (dùng nguyên nghĩa này nếu thuật ngữ xuất hiện)\n"
        f"{fixed}\n\n## Không phải thuật ngữ (đã chốt — KHÔNG đưa vào terms)\n{banned}\n\n"
        f"## Transcript\n{transcript}"
    )
    return [
        {"role": "developer", "content": glossary_prompt_text()},
        {"role": "user", "content": user},
    ]


def generate_glossary(
    client: LLMClient,
    *,
    model: str,
    reasoning_effort: str,
    transcript: str,
    overrides: list[GlossaryTerm],
    title: str | None = None,
    excluded: list[str] | None = None,
) -> tuple[GlossaryLLMResult, Usage]:
    messages = build_glossary_messages(transcript, overrides, title, excluded)
    out, usage = client.parse(
        model=model, messages=messages, schema=GlossaryOut, reasoning_effort=reasoning_effort
    )
    terms: list[GlossaryTerm] = []
    seen: set[str] = set()
    for t in out.terms:
        en, vi = t.en.strip(), t.vi.strip()
        if not en or not vi or en.lower() in seen:
            continue
        seen.add(en.lower())
        aliases = [a.strip() for a in t.aliases if a.strip() and a.strip().lower() != en.lower()]
        terms.append(GlossaryTerm(en=en, vi=vi, aliases=aliases))
    return GlossaryLLMResult(summary=out.summary.strip(), terms=terms), usage


# ---------------------------------------------------------------------------
# Gắn thuật ngữ cho cue (task 7.1, design D11)
# ---------------------------------------------------------------------------


def assign_terms(
    sentence_en: str, cue_vis: Sequence[str], glossary: Sequence[GlossaryTerm]
) -> list[list[str]]:
    """Danh sách thuật ngữ cho từng cue của một câu (hàm thuần, dùng lại cho `reglossary`).

    - Tập thuật ngữ lấy từ câu EN (nguồn sự thật, D9).
    - Mỗi thuật ngữ gắn vào mọi cue có phần VI chứa nó, theo thứ tự xuất hiện trong VI.
    - Thuật ngữ không có trong VI của cue nào → gắn vào cue đầu tiên, đứng sau cùng.
    - Không trùng lặp trong một cue.
    """
    required = find_terms(sentence_en, glossary)
    result: list[list[str]] = []
    placed: set[str] = set()
    for vi in cue_vis:
        here = [t for t in find_terms(vi, glossary) if t in required]
        placed.update(here)
        result.append(here)
    if result:
        result[0].extend(t for t in required if t not in placed and t not in result[0])
    return result
