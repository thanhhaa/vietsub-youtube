"""Kiểm tra kết quả dịch (task 4.4, design D6, D20–D24, D27–D29) — toàn hàm thuần (trừ đọc allowlist).

- `check_chunk`: tính toàn vẹn của một cụm (đủ id, không thừa, không rỗng).
- `missing_terms` / `compute_warnings`: cảnh báo theo câu (thiếu thuật ngữ, tỉ lệ độ dài,
  từ tiếng Anh, chữ ngôn ngữ khác, mất nhãn người nói).
- `gloss_issues`: vấn đề nghĩa glossary.
- `compute_review`: báo cáo theo câu + theo thuật ngữ, đánh dấu mục đã bỏ qua.

Pipeline, `reglossary`, `review.md` và API đều đi qua `compute_warnings`/`compute_review`
nên số đếm ở mọi nơi nhất quán (D20).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import yaml

from vietsub.glossary import find_terms, locate_terms
from vietsub.models import (
    GlossaryEntry,
    GlossaryTerm,
    GlossaryWarning,
    GlossReason,
    ReviewConflict,
    ReviewGlossaryItem,
    ReviewIssue,
    ReviewReport,
    ReviewSentence,
    Sentence,
    TranslationWarning,
    WordAction,
)


def check_chunk(sent_ids: Sequence[int], items: Iterable[tuple[int, str]]) -> list[str]:
    """Danh sách vấn đề của một cụm; rỗng nghĩa là hợp lệ."""
    expected = set(sent_ids)
    problems: list[str] = []
    seen: set[int] = set()
    for item_id, vi in items:
        if item_id not in expected:
            problems.append(f"id thừa {item_id}")
        elif item_id in seen:
            problems.append(f"id trùng {item_id}")
        elif not vi.strip():
            problems.append(f"bản dịch rỗng cho id {item_id}")
        seen.add(item_id)
    missing = sorted(expected - seen)
    if missing:
        problems.append(f"thiếu id {missing}")
    return problems


def missing_terms(en: str, vi: str, glossary: Sequence[GlossaryTerm]) -> list[str]:
    """Thuật ngữ có trong câu EN nhưng không có trong câu VI (cùng bộ so khớp D9)."""
    required = find_terms(en, glossary)
    if not required:
        return []
    present = set(find_terms(vi, glossary))
    return [t for t in required if t not in present]


# Câu EN ngắn hơn ngưỡng này ("Yeah.", "It's slightly biased.") cho tỉ lệ độ dài nhiễu → không xét.
MIN_RATIO_CHECK_CHARS = 25


def length_ratio(en: str, vi: str) -> float:
    en_len = len(en.strip())
    return len(vi.strip()) / en_len if en_len else 1.0


# ---------------------------------------------------------------------------
# Danh sách cho phép (D29)
# ---------------------------------------------------------------------------

# Từ vay mượn phổ biến, không bao giờ báo (chốt ở task hiệu chỉnh 2.7).
BUILTIN_ALLOW: frozenset[str] = frozenset({
    # từ vay mượn
    "internet", "email", "video", "online", "offline", "website", "web", "blog", "app", "file",
    "chat", "game", "laptop", "slide", "link", "ok", "code", "demo", "vector", "zip",
    # đơn vị
    "bit", "byte", "kilobyte", "megabyte", "gigabyte", "terabyte",
    # ký hiệu toán đọc thành lời
    "alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta", "iota", "kappa",
    "lambda", "mu", "nu", "xi", "omicron", "pi", "rho", "sigma", "tau", "upsilon", "phi", "chi",
    "psi", "omega", "sub", "max", "min", "cosin", "log",
})


class AllowlistError(ValueError):
    """File danh sách cho phép sai cú pháp/cấu trúc; thông điệp nêu `đường_dẫn:dòng:cột`."""

    def __init__(self, path: Path, message: str, line: int | None, column: int | None) -> None:
        self.path = path
        self.line = line
        self.column = column
        where = f"{path}:{line}:{column}" if line is not None else str(path)
        super().__init__(f"File danh sách cho phép lỗi tại {where}: {message}")


_STR_TAG = "tag:yaml.org,2002:str"


def load_allowlist(path: Path) -> frozenset[str]:
    """Tập từ (chữ thường) trong file của người dùng. Không có file → rỗng."""
    if not path.exists():
        return frozenset()
    try:
        root = yaml.compose(path.read_text(encoding="utf-8"), Loader=yaml.SafeLoader)
    except yaml.MarkedYAMLError as exc:
        mark = exc.problem_mark or exc.context_mark
        raise AllowlistError(path, str(exc.problem or exc), mark.line + 1 if mark else None,
                             mark.column + 1 if mark else None) from exc
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        raise AllowlistError(path, str(exc), None, None) from exc
    if root is None:
        return frozenset()
    if not isinstance(root, yaml.SequenceNode):
        m = root.start_mark
        raise AllowlistError(path, "gốc file phải là danh sách `- từ`", m.line + 1, m.column + 1)
    words: set[str] = set()
    for node in root.value:
        if not isinstance(node, yaml.ScalarNode) or node.tag != _STR_TAG or not node.value.strip():
            m = node.start_mark
            raise AllowlistError(path, "mỗi phần tử phải là chuỗi không rỗng", m.line + 1,
                                 m.column + 1)
        words.add(" ".join(node.value.split()).lower())
    return frozenset(words)


def allowed_words(path: Path) -> frozenset[str]:
    """`BUILTIN_ALLOW` ∪ file người dùng (raise `AllowlistError` khi file hỏng)."""
    return BUILTIN_ALLOW | load_allowlist(path)


def _forms(word: str) -> set[str]:
    """Dạng gốc có thể của `word` (chữ thường): chính nó, bỏ `s`/`es`, bỏ sở hữu `'s`."""
    w = word.lower().replace("’", "'")
    if w.endswith("'s"):
        w = w[:-2]
    forms = {w}
    if w.endswith("es") and len(w) > 3:
        forms.add(w[:-2])
    if w.endswith("s") and len(w) > 2:
        forms.add(w[:-1])
    return forms


def forms_overlap(a: str, b: str) -> bool:
    """Hai từ/cụm là cùng một từ theo quy tắc `_forms` (D21 quy tắc 7, D44): hoa thường,
    số nhiều `s`/`es`, sở hữu `'s`. Khoảng trắng thừa được gộp."""
    return bool(_forms(" ".join(a.split())) & _forms(" ".join(b.split())))


def find_conflicts(allowlist: Collection[str], excluded: Collection[str]) -> list[ReviewConflict]:
    """Cặp (từ cho phép của người dùng, mục `từ: ~`) cùng một từ theo `forms_overlap` (D44).
    Không tính `BUILTIN_ALLOW` — truyền vào chỉ danh sách của người dùng."""
    allow = sorted({" ".join(a.split()).lower() for a in allowlist})
    banned = sorted({" ".join(e.split()).lower() for e in excluded})
    return [ReviewConflict(allow=a, excluded=e) for a in allow for e in banned if forms_overlap(a, e)]


def _in_words(word: str, words: Collection[str]) -> bool:
    return any(f in words for f in _forms(word))


# ---------------------------------------------------------------------------
# Âm tiết tiếng Việt viết không dấu (D21, quy tắc 2)
# ---------------------------------------------------------------------------

_INITIALS = ("ngh", "ng", "nh", "ch", "gh", "gi", "kh", "ph", "qu", "th", "tr",
             "b", "c", "d", "g", "h", "k", "l", "m", "n", "p", "r", "s", "t", "v", "x")

# Vần tiếng Việt (bỏ dấu) KHÔNG kết thúc bằng p/t/c/ch — âm tiết tắc luôn mang sắc/nặng
# nên không thể xuất hiện ở dạng không dấu.
_RHYMES: frozenset[str] = frozenset("""
a e i o u y
ai ao au ay eo eu ia iu oa oe oi ua ue ui uo uu uy
ieu yeu oai oay oao oeo uay uoi uou uya uyu
am an ang anh em en eng enh im in inh om on ong oong um un ung
iem ien ieng yem yen oam oan oang oanh oen uan uang uenh uom uon uong uyen uynh
""".split())


def is_vietnamese_syllable(token: str) -> bool:
    """`token` (ASCII) có thể là một âm tiết tiếng Việt viết không dấu: phụ âm đầu? + vần."""
    t = token.lower()
    if not t.isascii() or not t.isalpha():
        return False
    if t in _RHYMES or t == "gi":
        return True
    for ini in _INITIALS:
        if t.startswith(ini) and t[len(ini):] in _RHYMES:
            return True
    return False


# ---------------------------------------------------------------------------
# Tách token và nhận diện từ tiếng Anh (D21, D24)
# ---------------------------------------------------------------------------

# Cụm liền nhau (không có khoảng trắng): chữ/số/`_`, nối bằng `'`, `-` hoặc `.`.
_COMPOUND_RE = re.compile(r"\w+(?:['’.\-]\w+)*")
_PART_RE = re.compile(r"[^-]+")
_BACKTICK_RE = re.compile(r"`[^`]*`")
_SENTENCE_START_RE = re.compile(r"(?:^\s*|[.?!…:][\"'”’)\]»]*\s+)[\"'“‘(\[«]*$")
_PHRASE_GAP_RE = re.compile(r"[\s-]*")


@dataclass(frozen=True)
class _Token:
    start: int
    end: int
    text: str
    english: bool  # True = từ tiếng Anh cần báo


def _spans_overlap(start: int, end: int, spans: Sequence[tuple[int, int]]) -> bool:
    return any(start < e and s < end for s, e in spans)


def _word_forms(text: str) -> set[str]:
    """Mọi dạng gốc của các từ viết thường trong `text` (câu EN)."""
    forms: set[str] = set()
    for w in re.findall(r"[A-Za-z']+", text.replace("’", "'")):
        if w.islower():
            forms |= _forms(w)
    return forms


def _classify_part(part: str, *, allow: Collection[str], at_start: bool,
                   en_words: set[str] | None) -> bool:
    """True khi `part` (ASCII) là từ tiếng Anh cần báo — các quy tắc 2–7 của D21."""
    core = part.replace("’", "'").split("'")[0]
    if len(core) <= 1:  # ký hiệu (x, k) — quy tắc 4
        return False
    if is_vietnamese_syllable(core):  # quy tắc 2
        return False
    if core.isupper():  # quy tắc 3
        return False
    if any(ch.isdigit() for ch in part) or any(ch.isupper() for ch in core[1:]):  # quy tắc 4
        return False
    if core[0].isupper():  # quy tắc 6: tên riêng, trừ từ thường viết hoa đầu câu
        if not (at_start and en_words is not None and _forms(core) & en_words):
            return False
    if _in_words(part, allow):  # quy tắc 7
        return False
    return True


def _scan(text: str, *, allow: Collection[str], protected: Sequence[tuple[int, int]],
          en: str | None) -> list[_Token]:
    """Mọi token theo thứ tự; `english=True` cho từ tiếng Anh không thuộc trường hợp loại trừ.

    `protected`: vùng không báo (thuật ngữ glossary, backtick). `en`: câu gốc để xét ngoại lệ
    đầu câu của quy tắc 6; `None` → không có ngoại lệ (nghĩa glossary, D24).
    """
    skip = list(protected) + [(m.start(), m.end()) for m in _BACKTICK_RE.finditer(text)]
    en_words = _word_forms(en) if en is not None else None
    tokens: list[_Token] = []
    for comp in _COMPOUND_RE.finditer(text):
        word = comp.group()
        # Chữ ngoài ASCII → tiếng Việt; có `.`/`_` → code; không có chữ cái → số.
        plain = (not word.isascii() or "." in word or "_" in word
                 or not any(ch.isalpha() for ch in word))
        parts: list[_Token] = []
        for part in _PART_RE.finditer(word):
            start, end = comp.start() + part.start(), comp.start() + part.end()
            english = (
                not plain
                and not _spans_overlap(start, end, skip)
                and _classify_part(
                    part.group(), allow=allow,
                    at_start=bool(_SENTENCE_START_RE.search(text[:start])),
                    en_words=en_words,
                )
            )
            parts.append(_Token(start, end, part.group(), english))
        if len(parts) > 1 and any(t.english for t in parts):
            # Từ nối gạch có một phần tiếng Anh → cả từ là một cụm ("state-of-the-art").
            parts = [t if _spans_overlap(t.start, t.end, skip) or not any(ch.isalpha() for ch in t.text)
                     else _Token(t.start, t.end, t.text, True) for t in parts]
        tokens.extend(parts)
    return tokens


def _phrases(text: str, tokens: Sequence[_Token]) -> list[tuple[int, int]]:
    """Gộp token tiếng Anh liền nhau (chỉ cách bởi khoảng trắng hoặc `-`) thành cụm."""
    spans: list[tuple[int, int]] = []
    prev_english = False
    for tok in tokens:
        if tok.english:
            if prev_english and spans and _PHRASE_GAP_RE.fullmatch(text[spans[-1][1]:tok.start]):
                spans[-1] = (spans[-1][0], tok.end)
            else:
                spans.append((tok.start, tok.end))
        prev_english = tok.english
    return spans


def _squash(text: str) -> str:
    return re.sub(r"[\s\-]+", "", text.lower())


def _variant_forms(text: str) -> set[str]:
    w = _squash(text)
    forms = {w}
    if w.endswith("ies") and len(w) > 4:
        forms.add(w[:-3] + "y")
    if w.endswith("es") and len(w) > 3:
        forms.add(w[:-2])
    if w.endswith("s") and len(w) > 2:
        forms.add(w[:-1])
    return forms


def _unflag_variants(text: str, tokens: list[_Token], glossary: Sequence[GlossaryTerm]) -> list[_Token]:
    """Bỏ báo dãy token tiếng Anh liền nhau là biến thể viết của thuật ngữ glossary (D21 quy tắc 1):
    trùng thuật ngữ/alias khi bỏ khoảng trắng và gạch nối, tính số nhiều `s/es/ies`."""
    keys = {_squash(p) for g in glossary for p in (g.en, *g.aliases) if p.strip()}
    if not keys:
        return tokens
    result = list(tokens)
    i = 0
    while i < len(result):
        if not result[i].english:
            i += 1
            continue
        j = i  # dãy token tiếng Anh liền nhau result[i..j]
        while (j + 1 < len(result) and result[j + 1].english
               and _PHRASE_GAP_RE.fullmatch(text[result[j].end:result[j + 1].start])):
            j += 1
        for a in range(i, j + 1):
            for b in range(j, a - 1, -1):
                span = text[result[a].start:result[b].end]
                if _variant_forms(span) & keys:
                    for k in range(a, b + 1):
                        t = result[k]
                        result[k] = _Token(t.start, t.end, t.text, False)
                    break
        i = j + 1
    return result


@dataclass(frozen=True)
class EnglishPhrase:
    text: str
    action: WordAction


def english_words(
    en: str,
    vi: str,
    glossary: Sequence[GlossaryTerm],
    allow: Collection[str] = BUILTIN_ALLOW,
    *,
    excluded: Collection[str] = (),
) -> list[EnglishPhrase]:
    """Cụm tiếng Anh ngoài glossary trong câu VI (D21), không trùng (so chữ thường).

    `excluded`: từ loại trừ của file ghi đè (`từ: ~`) — cụm chứa chúng gợi ý `translate`.
    """
    protected = [(m.start, m.end) for m in locate_terms(vi, glossary)]
    tokens = _unflag_variants(vi, _scan(vi, allow=allow, protected=protected, en=en), glossary)
    banned = {e.lower() for e in excluded}
    result: list[EnglishPhrase] = []
    seen: set[str] = set()
    for start, end in _phrases(vi, tokens):
        phrase = vi[start:end]
        key = phrase.lower()
        if key in seen or key in allow:
            continue
        seen.add(key)
        words = phrase.split()
        multi = len(words) >= 2
        has_banned = any(_in_words(w, banned) for w in re.split(r"[\s-]+", phrase)) or (
            _in_words(" ".join(words), banned)
        )
        result.append(EnglishPhrase(phrase, "glossary" if multi and not has_banned else "translate"))
    return result


# ---------------------------------------------------------------------------
# Chữ ngôn ngữ khác (D22) và nhãn người nói (D23)
# ---------------------------------------------------------------------------


def _is_foreign_letter(ch: str) -> bool:
    if not ch.isalpha():
        return False
    name = unicodedata.name(ch, "")
    return not (name.startswith("LATIN") or name.startswith("GREEK"))


def foreign_script(en: str, vi: str) -> list[str]:
    """Các đoạn chữ thuộc hệ chữ khác Latin/Hy Lạp có trong VI mà EN không có (D22)."""
    runs: list[str] = []
    current: list[str] = []
    for ch in vi:
        if _is_foreign_letter(ch) and ch not in en:
            current.append(ch)
        elif current and unicodedata.category(ch).startswith("M"):
            current.append(ch)  # dấu kết hợp bên trong đoạn chữ (Arabic, Devanagari…)
        elif current:
            runs.append("".join(current))
            current = []
    if current:
        runs.append("".join(current))
    return list(dict.fromkeys(runs))


_EN_LABEL_RE = re.compile(r"^([A-Z][A-Z.'’-]*(?:\s+[A-Z][A-Z.'’-]*){0,3}):\s")
_VI_LABEL_RE = re.compile(r"^([^\s:]+(?:\s+[^\s:]+){0,3}):")


def speaker_label(en: str, vi: str) -> str | None:
    """Nhãn người nói của EN (vd. "SARA BEERY:") khi VI không mở đầu bằng nhãn (D23)."""
    m = _EN_LABEL_RE.match(en.strip())
    if not m:
        return None
    v = _VI_LABEL_RE.match(vi.strip())
    if v and any(ch.isalpha() for ch in v.group(1)) and not any(ch.islower() for ch in v.group(1)):
        return None
    return m.group(1) + ":"


# ---------------------------------------------------------------------------
# Nghĩa glossary (D24)
# ---------------------------------------------------------------------------


def gloss_issues(
    glossary: Sequence[GlossaryTerm], allow: Collection[str] = BUILTIN_ALLOW
) -> list[GlossaryWarning]:
    """Mục glossary có nghĩa mở đầu bằng tiếng Anh, chứa từ tiếng Anh, hoặc chứa chính nó."""
    result: list[GlossaryWarning] = []
    for entry in glossary:
        vi = entry.vi
        others = [g for g in glossary if g.en.lower() != entry.en.lower()]
        other_spans = [(m.start, m.end) for m in locate_terms(vi, others)]
        self_spans = [(m.start, m.end) for m in locate_terms(vi, [entry])
                      if not _spans_overlap(m.start, m.end, other_spans)]
        reasons: list[GlossReason] = []
        words: list[str] = []

        bare = _scan(vi, allow=allow, protected=[], en=None)
        first = next((t for t in bare if any(ch.isalpha() for ch in t.text)), None)
        if first is not None and first.english:
            reasons.append("starts_english")
            lead = next(((s, e) for s, e in other_spans + self_spans if s <= first.start < e), None)
            if lead is None:
                lead = next(((s, e) for s, e in _phrases(vi, bare) if s <= first.start < e),
                            (first.start, first.end))
            words.append(vi[lead[0]:lead[1]])

        tokens = _scan(vi, allow=allow, protected=other_spans + self_spans, en=None)
        english = [vi[s:e] for s, e in _phrases(vi, tokens)]
        if english:
            reasons.append("english_word")
            words.extend(english)
        if self_spans:
            reasons.append("self_term")
            words.extend(vi[s:e] for s, e in self_spans)
        if reasons:
            result.append(GlossaryWarning(term=entry.en, reasons=reasons,
                                          words=list(dict.fromkeys(words))))
    return result


# ---------------------------------------------------------------------------
# Tổng hợp (D20, D27)
# ---------------------------------------------------------------------------


def compute_warnings(
    sentences: Sequence[Sentence],
    translations: Mapping[int, str],
    glossary: Sequence[GlossaryTerm],
    min_length_ratio: float,
    *,
    allow: Collection[str] = BUILTIN_ALLOW,
    excluded: Collection[str] = (),
) -> list[TranslationWarning]:
    """Cảnh báo cho mọi câu đã dịch; câu chưa dịch bị bỏ qua."""
    warnings: list[TranslationWarning] = []
    for s in sentences:
        vi = translations.get(s.id)
        if vi is None:
            continue
        lost = missing_terms(s.text, vi, glossary)
        if lost:
            warnings.append(TranslationWarning(type="missing_term", id=s.id, terms=lost))
        ratio = length_ratio(s.text, vi)
        if len(s.text.strip()) >= MIN_RATIO_CHECK_CHARS and ratio < min_length_ratio:
            warnings.append(TranslationWarning(type="length_ratio", id=s.id, ratio=round(ratio, 3)))
        phrases = english_words(s.text, vi, glossary, allow, excluded=excluded)
        if phrases:
            warnings.append(TranslationWarning(type="english_word", id=s.id,
                                               words=[p.text for p in phrases],
                                               actions=[p.action for p in phrases]))
        runs = foreign_script(s.text, vi)
        if runs:
            warnings.append(TranslationWarning(type="foreign_script", id=s.id, words=runs))
        label = speaker_label(s.text, vi)
        if label:
            warnings.append(TranslationWarning(type="speaker_label", id=s.id, label=label))
    return warnings


def issue_key(kind: str, ident: int | str, detail: str = "") -> str:
    """Khoá vấn đề (D27): `"{type}:{id}:{chi tiết}"` hoặc `"gloss:{term}:{reason}"`."""
    return f"{kind}:{ident}:{detail.lower()}" if detail else f"{kind}:{ident}"


def sentence_issues(w: TranslationWarning) -> list[ReviewIssue]:
    """Tách một cảnh báo theo câu thành các vấn đề có khoá riêng."""
    if w.type == "english_word":
        actions = w.actions or ["translate"] * len(w.words or [])
        return [ReviewIssue(key=issue_key(w.type, w.id, p), type=w.type, words=[p], actions=[a])
                for p, a in zip(w.words or [], actions, strict=False)]
    if w.type == "foreign_script":
        return [ReviewIssue(key=issue_key(w.type, w.id, r), type=w.type, words=[r])
                for r in w.words or []]
    if w.type == "missing_term":
        return [ReviewIssue(key=issue_key(w.type, w.id, t), type=w.type, terms=[t])
                for t in w.terms or []]
    if w.type == "speaker_label":
        return [ReviewIssue(key=issue_key(w.type, w.id, w.label or ""), type=w.type, label=w.label)]
    return [ReviewIssue(key=issue_key(w.type, w.id), type=w.type, ratio=w.ratio)]


def glossary_issues(g: GlossaryWarning) -> list[ReviewIssue]:
    return [ReviewIssue(key=issue_key("gloss", g.term, r), type="gloss", reason=r, words=g.words)
            for r in g.reasons]


def compute_review(
    video_id: str,
    sentences: Sequence[Sentence],
    translations: Mapping[int, str],
    glossary: Sequence[GlossaryEntry],
    *,
    warnings: Sequence[TranslationWarning],
    glossary_warnings: Sequence[GlossaryWarning],
    ignored: Collection[str] = frozenset(),
) -> ReviewReport:
    """Báo cáo kiểm tra (D20, D31) từ cảnh báo đã tính; vấn đề có khoá trong `ignored` được đánh dấu.

    Mọi số đếm tính theo MỤC (một câu hoặc một thuật ngữ, D27): `open` = số mục còn ít nhất một vấn
    đề chưa bỏ qua; `counts[type]` = số mục có ít nhất một vấn đề loại đó chưa bỏ qua; `ignored` = số
    mục có ít nhất một vấn đề đã bỏ qua.
    """
    counts: dict[str, int] = {}
    n_open = n_ignored = 0

    def tally(issues: list[ReviewIssue]) -> list[ReviewIssue]:
        nonlocal n_open, n_ignored
        for issue in issues:
            issue.ignored = issue.key in ignored
        open_types = list(dict.fromkeys(i.type for i in issues if not i.ignored))
        if open_types:
            n_open += 1
        for kind in open_types:
            counts[kind] = counts.get(kind, 0) + 1
        if any(i.ignored for i in issues):
            n_ignored += 1
        return issues

    by_id: dict[int, list[ReviewIssue]] = {}
    for w in warnings:
        by_id.setdefault(w.id, []).extend(sentence_issues(w))
    rows = [
        ReviewSentence(id=s.id, start=s.start, end=s.end, en=s.text,
                       vi=translations.get(s.id, ""), issues=tally(by_id[s.id]))
        for s in sentences if s.id in by_id
    ]
    by_term = {g.term.lower(): g for g in glossary_warnings}
    gloss_rows = [
        ReviewGlossaryItem(term=e.en, vi=e.vi, source=e.source,
                           issues=tally(glossary_issues(by_term[e.en.lower()])))
        for e in glossary if e.en.lower() in by_term
    ]
    return ReviewReport(video_id=video_id, counts=counts, open=n_open, ignored=n_ignored,
                        sentences=rows, glossary=gloss_rows)
