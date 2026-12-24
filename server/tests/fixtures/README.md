# Fixtures

**Mọi file ở đây là dữ liệu tự dựng.** Câu chữ, bản dịch, thời gian và ID (video, request, transcript) đều do dự án
tự viết; không file nào chứa lời thoại hay phụ đề của video thật. Các ID `synthLect01`, `synthAuto01`, `synthVlog01`,
`noSubsVid01` không trỏ tới video nào. Cấu trúc JSON/VTT theo đúng dạng YouTube và các dịch vụ transcription trả về.
Không chứa key hay dữ liệu cá nhân.

| File | Nội dung | Ca được phủ |
|---|---|---|
| `manual_synthLect01.json3`, `.vtt` | Phụ đề tác giả của một bài giảng 12 phút (294 mảnh → 139 câu); hai file cùng text và thời gian | xuống dòng trong seg; `wpWinPosId` 1/2; tag âm thanh ở đầu rồi khoảng lặng dài; `[LAUGHTER]`, `[INAUDIBLE]`; nhãn người nói; mảnh chứa cuối câu này và đầu câu kia; câu quá 40 từ bị ngắt ở khoảng trống dài nhất; khoảng lặng > 1,2 s giữa câu; viết tắt (`Dr.`, `Mr.`, `approx.`, `e.g.`) ở cuối mảnh; số thập phân; thuật ngữ lặp lại |
| `golden_synthLect01_source.json`, `golden_synthLect01_sentences.json` | Kết quả parse và ghép câu của bài giảng | hồi quy giống hệt từng byte; đọc rồi ghi lại không đổi |
| `translation_synthLect01.json` | Bản dịch tiếng Việt, khoá là `id` câu trong golden | chia cue trên cả bài: câu ngắn một cue, câu dài nhiều cue, câu EN một từ mà bản dịch dài (cue thiếu phần EN) |
| `terms_synthLect01.json` | Danh sách thuật ngữ giữ nguyên, có `aliases` | không ngắt cue giữa thuật ngữ; so khớp số nhiều và alias (`SGD`, `backprop`) |
| `auto_synthAuto01.json3` | Phụ đề tự sinh, 308 event | event đầu không có `segs`; event chồng thời gian (cuộn 2 dòng); event `aAppend` chỉ có `"\n"`; `tOffsetMs`, `acAsrConf`; chữ thường, không dấu câu; từ đệm "um", "uh"; khoảng lặng thật; dòng một từ |
| `info_synthAuto01.json` | Metadata: `subtitles` rỗng, `automatic_captions` có `en-orig`/`en` (url `fixture://…`) | chỉ có phụ đề tự sinh |
| `info_no_subs.json` | Metadata: `subtitles` và `automatic_captions` đều rỗng | luôn đi nhánh transcription |
| `transcribed_synthVlog01_source.json` | Transcript kiểu Whisper, 63 mảnh, không có thời gian từ | ranh giới câu nằm giữa mảnh; câu ngắn vắt qua hai mảnh; câu một từ; mốc ước lượng 384,1 s |
| `silences_synthVlog01_370_400.json` | Khoảng lặng 370–400 s, dạng kết quả ffmpeg `silencedetect` | bám ranh giới câu vào giữa khoảng lặng 384,604–385,081 s |
| `deepgram_synthVlog01_short.json` | Phản hồi Deepgram nova-3, giây | "kinda", "wanna"; `punctuated_word`; hai đoạn cách nhau 50 s; một từ có `start` lùi trước `end` của từ trước |
| `revai_synthVlog01_short.json` | Phản hồi Rev.ai machine (verbatim), giây | "kinda", "wanna"; từ đệm "Um,"; phần tử `punct` tách riêng; dấu nháy dính vào từ; ba monologue |
| `assemblyai_synthVlog01_short.json` | Phản hồi AssemblyAI stt-3-7, mili giây | "kind of", "want to"; từ đệm "Um," đúng một lần; số viết "9"; dấu "-" cuối từ |
| `legacy_meta_glossary.json` | `meta.json` dạng cũ có glossary | đọc cache cũ |
| `word_forms_cases.json` | Cặp từ và dạng gốc | dùng chung cho test dạng từ |

## Sinh lại golden

Chỉ sinh lại khi cố ý đổi `manual_synthLect01.json3` hoặc quy tắc parse/ghép câu; xem kỹ diff trước khi commit. Số câu
đổi thì phải sửa `translation_synthLect01.json` theo. Chạy trong `server/`:

```bash
uv run --frozen python - <<'PY'
from pathlib import Path
from vietsub.cache import atomic_write_json
from vietsub.fetch import parse_json3
from vietsub.segment import build_sentences

d = Path("tests/fixtures")
segs = parse_json3((d / "manual_synthLect01.json3").read_text(encoding="utf-8"))
atomic_write_json(d / "golden_synthLect01_source.json", segs)
atomic_write_json(d / "golden_synthLect01_sentences.json", build_sentences(segs))
PY
```
