"""Dòng lệnh `vietsub`: `run [--force[=BƯỚC]]`, `review`, `export`, `push`, `serve`,
`cleanup-glossary`, `refresh-stale` (task 5.5, 8.2; add-export-dir D54; add-cloud-dashboard D90;
remove-glossary-add-word-lookup D121, D123)."""

from __future__ import annotations

import argparse
import io
import logging
import signal
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import FrameType

from vietsub import cloud, config
from vietsub.config import Settings
from vietsub.cache import STEP_OUTPUTS, VideoCache
from vietsub.cost import Pricing, audio_cost, load_pricing, token_cost
from vietsub.export import export_video
from vietsub.fetch import VideoSource
from vietsub.ids import InvalidVideoId, parse_video_id
from vietsub.llm import LLMClient
from vietsub.models import Meta, Usage
from vietsub.pipeline import NEXT_USAGE, PipelineError, PipelineResult, parse_force, run_pipeline
from vietsub.review import ReviewError, render_review

log = logging.getLogger(__name__)

STAGE_LABELS = {
    "source": "Lấy phụ đề",
    "sentences": "Ghép câu",
    "summary": "Tóm tắt chủ đề",
    "translation": "Dịch",
    "cues": "Chia cue",
    "done": "Xong",
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="vietsub", description="Tạo phụ đề tiếng Việt cho video YouTube tiếng Anh."
    )
    sub = parser.add_subparsers(dest="command", required=True, metavar="<lệnh>")
    run = sub.add_parser("run", help="chạy pipeline cho một video, rồi tạo review.md")
    run.add_argument("video", help="URL hoặc ID video YouTube")
    run.add_argument(
        "--force", nargs="?", const="", default=None, metavar="BƯỚC",
        help="làm lại từ bước: source | translation | cues (không ghi bước = translation)",
    )
    review = sub.add_parser("review", help="tạo lại review.md từ cache (không tốn phí)")
    review.add_argument("video", help="URL hoặc ID video YouTube")
    export = sub.add_parser(
        "export", help="xuất en.srt, vi.srt, cues.json của video đã dịch ra thư mục xuất (không tốn phí)"
    )
    export.add_argument("videos", nargs="*", metavar="video", help="URL hoặc ID video YouTube")
    export.add_argument("--all", action="store_true", help="mọi video đã có cues.json trong cache")
    push = sub.add_parser(
        "push", help="đồng bộ lại en.srt, vi.srt, cues.json, vi.ogg (nếu có) và danh sách video lên Cloudflare R2 "
                     "(không tốn phí)"
    )
    push.add_argument("videos", nargs="*", metavar="video", help="URL hoặc ID video YouTube")
    push.add_argument("--all", action="store_true", help="mọi video đã có cues.json trong cache")
    sub.add_parser("serve", help="chạy server local cho Chrome extension")
    cleanup = sub.add_parser(
        "cleanup-glossary",
        help="xoá glossary_llm.json của mọi video và file glossary ghi đè cũ (không tốn phí)",
    )
    cleanup.add_argument("--dry-run", action="store_true", help="chỉ liệt kê, không xoá")
    refresh = sub.add_parser(
        "refresh-stale", help="làm mới lần lượt mọi video có phụ đề cũ (TỐN PHÍ, hỏi trước khi chạy)"
    )
    refresh.add_argument("--dry-run", action="store_true", help="chỉ in bảng chi phí, không chạy")
    refresh.add_argument("--yes", action="store_true", help="không hỏi xác nhận")
    return parser


class _Progress:
    def __init__(self) -> None:
        self.last: tuple[str, int] | None = None

    def __call__(self, stage: str, value: float) -> None:
        state = (stage, int(value * 100))
        if state == self.last:
            return
        self.last = state
        label = STAGE_LABELS.get(stage, stage)
        print(f"[{label}] {state[1]:3d}%", file=sys.stderr, flush=True)


def _review_safely(settings: Settings, video_id: str) -> None:
    try:
        path = render_review(settings, video_id)
    except ReviewError:
        return
    print(f"review.md: {path}")


def cmd_run(
    settings: Settings,
    video_id: str,
    *,
    force: str | None = None,
    llm: LLMClient | None = None,
    source: VideoSource | None = None,
) -> int:
    started = time.monotonic()
    try:
        result = run_pipeline(
            settings, video_id, llm=llm, source=source, on_progress=_Progress(), force=force
        )
    except PipelineError as exc:
        print(f"Lỗi: {exc}", file=sys.stderr)
        _review_safely(settings, video_id)
        return 1
    meta = result.meta
    elapsed = time.monotonic() - started
    run = result.run_usage
    print(
        f"Hoàn tất {video_id} trong {elapsed:.0f} s · lần chạy này: tokens in/cached/out = "
        f"{run.tokens_in}/{run.tokens_cached}/{run.tokens_out}, chi phí ≈ ${result.run_cost_usd:.4f}"
        f" · tổng của kết quả trong cache ≈ ${meta.cost_usd:.4f}"
    )
    if meta.cost_usd > settings.cost_warn_usd:
        print(
            f"Cảnh báo: chi phí vượt ngưỡng ${settings.cost_warn_usd:.2f} (VIETSUB_COST_WARN_USD).",
            file=sys.stderr,
        )
    if meta.warnings:
        print(f"{len(meta.warnings)} cảnh báo dịch — xem review.md.")
    _review_safely(settings, video_id)
    return 0


def cmd_review(settings: Settings, video_id: str) -> int:
    try:
        path = render_review(settings, video_id)
    except (ReviewError, ValueError) as exc:
        print(f"Lỗi: {exc}", file=sys.stderr)
        return 1
    print(f"review.md: {path}")
    return 0


def cmd_export(settings: Settings, video_ids: Sequence[str], *, all_videos: bool = False) -> int:
    """Xuất video đã dịch ra `settings.export_dir` (D54): sao từ cache, không gọi mạng."""
    export_dir = settings.export_dir
    if export_dir is None:
        print("Lỗi: việc xuất đang tắt — đặt VIETSUB_EXPORT_DIR trong server/.env "
              "(vd. VIETSUB_EXPORT_DIR=~/Documents/Vietsub).", file=sys.stderr)
        return 1
    cues_name = STEP_OUTPUTS["cues"]
    if all_videos:
        root = settings.cache_dir
        ids = sorted(p.name for p in root.iterdir() if (p / cues_name).is_file()) if root.is_dir() else []
    else:
        ids = list(video_ids)
    failed = 0
    done = 0
    for video_id in ids:
        cache = VideoCache(settings.cache_dir, video_id)
        if not cache.step_path("cues").is_file():
            print(f"Lỗi: video {video_id} chưa có {cues_name} trong cache — chạy `vietsub run` trước.",
                  file=sys.stderr)
            failed += 1
        elif export_video(cache, export_dir, max_chars=settings.cue_max_chars_per_line):
            done += 1
        else:
            print(f"Lỗi: không ghi được bản xuất của {video_id} vào {export_dir / video_id}.",
                  file=sys.stderr)
            failed += 1
    print(f"Đã xuất {done} video vào {export_dir}")
    return 1 if failed else 0


R2_ENV_VARS = ("VIETSUB_R2_ACCOUNT_ID", "VIETSUB_R2_ACCESS_KEY_ID", "VIETSUB_R2_SECRET_ACCESS_KEY",
               "VIETSUB_R2_BUCKET")


def _translated_ids(settings: Settings) -> list[str]:
    root = settings.cache_dir
    cues_name = STEP_OUTPUTS["cues"]
    return sorted(p.name for p in root.iterdir() if (p / cues_name).is_file()) if root.is_dir() else []


def cmd_push(settings: Settings, video_ids: Sequence[str], *, all_videos: bool = False) -> int:
    """Đồng bộ lại lên R2 (D90): ba file phụ đề, và file giọng nếu còn khớp, của từng video có
    `cues.json`, rồi `index.json` một lần.

    Chỉ đọc cache (trừ ghi lại bản file giọng đã đẩy, D202), không gọi dịch vụ trả phí, không xoá object nào
    trên R2."""
    if not settings.cloud_sync_enabled:
        names = settings.missing_cloud_settings() or list(R2_ENV_VARS)
        print("Lỗi: đồng bộ lên Cloudflare đang tắt — đặt " + ", ".join(names)
              + " trong server/.env (xem docs/cloud-dashboard.md).", file=sys.stderr)
        return 1
    try:
        store = cloud.cloud_store(settings)
    except Exception as exc:  # noqa: BLE001 — vd. thiếu boto3
        print(f"Lỗi: không tạo được kết nối R2: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    assert store is not None
    cues_name = STEP_OUTPUTS["cues"]
    ids = _translated_ids(settings) if all_videos else list(video_ids)
    failed = 0
    done = 0
    for video_id in ids:
        try:
            pushed = cloud.push_files(settings, video_id, store)
        except Exception as exc:  # noqa: BLE001 — một video lỗi không chặn các video khác
            print(f"Lỗi: không đồng bộ được {video_id}: {type(exc).__name__}: {exc}", file=sys.stderr)
            failed += 1
            continue
        if pushed:
            done += 1
        else:
            print(f"Lỗi: video {video_id} chưa có {cues_name} trong cache — chạy `vietsub run` trước.",
                  file=sys.stderr)
            failed += 1
    try:
        cloud.sync_index(settings, store)
    except Exception as exc:  # noqa: BLE001
        print(f"Lỗi: không ghi được danh sách video lên R2: {type(exc).__name__}: {exc}", file=sys.stderr)
        failed += 1
    print(f"Đã đồng bộ {done} video")
    return 1 if failed else 0


# --- Dọn dữ liệu glossary cũ (D121) ------------------------------------------------------------

LEGACY_GLOSSARY_FILE = "glossary_llm.json"
LEGACY_OVERRIDES_PATH = Path("~/.vietsub/glossary_overrides.yaml")


def legacy_glossary_files(settings: Settings, overrides_path: Path) -> list[Path]:
    """`glossary_llm.json` trong cache của mọi video, rồi file glossary ghi đè — chỉ file đang có."""
    root = settings.cache_dir
    files = sorted(p / LEGACY_GLOSSARY_FILE for p in root.iterdir()
                   if (p / LEGACY_GLOSSARY_FILE).is_file()) if root.is_dir() else []
    if overrides_path.is_file():
        files.append(overrides_path)
    return files


def cmd_cleanup_glossary(
    settings: Settings, *, dry_run: bool = False, overrides_path: Path | None = None
) -> int:
    """Xoá dữ liệu glossary cũ (D121). Không đụng file nào khác; chạy lại nhiều lần vẫn an toàn."""
    overrides = (overrides_path or LEGACY_OVERRIDES_PATH).expanduser()
    files = legacy_glossary_files(settings, overrides)
    for path in files:
        print(path)
    if dry_run:
        print(f"Sẽ xoá {len(files)} file (chạy lại không có --dry-run để xoá).")
        return 0
    removed = 0
    failed = 0
    for path in files:
        try:
            path.unlink()
            removed += 1
        except FileNotFoundError:
            continue
        except OSError as exc:
            print(f"Lỗi: không xoá được {path}: {exc}", file=sys.stderr)
            failed += 1
    print(f"Đã xoá {removed} file.")
    return 1 if failed else 0


# --- Làm mới hàng loạt video cũ (D123) -----------------------------------------------------------


@dataclass(frozen=True)
class StaleVideo:
    video_id: str
    title: str | None
    stale_from: str
    estimate_usd: float


def model_usage(meta: Meta) -> Usage:
    """Token của các bước dịch trong cache (tóm tắt + dịch), không gồm thao tác của bảng Kiểm tra và bản dịch lại dở.
    `meta.json` chưa ghi theo bước → tổng token."""
    if meta.step_usage:
        total = Usage()
        for step, usage in meta.step_usage.items():
            if step not in ("review", NEXT_USAGE):
                total = total + usage
        return total
    return Usage(tokens_in=meta.tokens_in, tokens_cached=meta.tokens_cached, tokens_out=meta.tokens_out)


def estimate_refresh(meta: Meta, stale_from: str, settings: Settings, pricing: Pricing) -> float:
    """Chi phí ước tính khi làm mới (D123): chi phí mô hình của lần dịch trước (transcript không đổi);
    bước cũ là `source` thì cộng phí audio theo dịch vụ chép lời đã dùng; chỉ `cues` cũ → 0."""
    if stale_from == "cues":
        return 0.0
    cost = token_cost(model_usage(meta), meta.model or settings.translate_model, pricing)
    if stale_from == "source":
        cost += audio_cost(meta.audio_minutes, meta.transcriber or settings.transcribe_model, pricing)
    return round(cost, 6)


def stale_videos(settings: Settings, pricing: Pricing) -> list[StaleVideo]:
    """Mọi video đã có `cues.json` mà `stale_from` khác `null`, theo ID. Chỉ đọc."""
    from vietsub.summary import summary_prompt_text
    from vietsub.translate import translate_prompt_text

    prompts = {"summary_prompt": summary_prompt_text(), "translate_prompt": translate_prompt_text()}
    result: list[StaleVideo] = []
    for video_id in _translated_ids(settings):
        cache = VideoCache(settings.cache_dir, video_id)
        stale = cache.stale_from(settings, **prompts)
        if stale is None:
            continue
        try:
            meta = cache.load_meta()
        except Exception:  # noqa: BLE001 — meta.json hỏng: vẫn liệt kê, chi phí không ước tính được
            meta = Meta()
        result.append(StaleVideo(video_id, meta.title, stale, estimate_refresh(meta, stale, settings, pricing)))
    return result


def _print_stale_table(videos: Sequence[StaleVideo]) -> None:
    print(f"{'ID':<11}  {'Bước cũ':<11}  {'Ước tính':>9}  Tiêu đề")
    for v in videos:
        print(f"{v.video_id:<11}  {v.stale_from:<11}  ${v.estimate_usd:>8.4f}  {v.title or ''}")
    total = sum(v.estimate_usd for v in videos)
    print(f"Tổng: {len(videos)} video, ước tính ≈ ${total:.4f}")


class _StopAfterCurrent:
    """Ctrl+C lần đầu: chạy nốt video đang dở rồi dừng; lần hai: dừng ngay."""

    def __init__(self) -> None:
        self.requested = False
        self._old: Callable[[int, FrameType | None], object] | int | None = None

    def __enter__(self) -> _StopAfterCurrent:
        try:
            self._old = signal.signal(signal.SIGINT, self._handle)
        except ValueError:  # không ở main thread (test) → bỏ qua
            self._old = None
        return self

    def _handle(self, signum: int, frame: FrameType | None) -> None:
        if self.requested:
            raise KeyboardInterrupt
        self.requested = True
        print("\nSẽ dừng sau video đang chạy (Ctrl+C lần nữa để dừng ngay).", file=sys.stderr, flush=True)

    def __exit__(self, *exc: object) -> None:
        if self._old is not None:
            signal.signal(signal.SIGINT, self._old)


RunFn = Callable[[Settings, str], PipelineResult]


def with_keys(settings: Settings) -> Settings:
    """Key (kho key → `server/.env`, D117) và dịch vụ chép lời đã chọn (D211) cho lệnh dòng lệnh, chụp một lần."""
    from vietsub.key_store import make_key_store, resolved_settings
    from vietsub.user_settings import with_user_choice

    return with_user_choice(resolved_settings(make_key_store(settings), settings))


def _default_run(settings: Settings, video_id: str) -> PipelineResult:
    return run_pipeline(settings, video_id, on_progress=_Progress())


def cmd_refresh_stale(
    settings: Settings,
    *,
    dry_run: bool = False,
    yes: bool = False,
    run: RunFn = _default_run,
    ask: Callable[[str], str] = input,
    pricing: Pricing | None = None,
) -> int:
    """Làm mới lần lượt mọi video có phụ đề cũ (D123), mỗi video như nút "Làm mới" (không chỉ định
    bước). Một video lỗi không chặn video sau."""
    pricing = pricing or load_pricing()
    videos = stale_videos(settings, pricing)
    if not videos:
        print("Không có video nào có phụ đề cũ.")
        return 0
    _print_stale_table(videos)
    if dry_run:
        return 0
    if not yes:
        total = sum(v.estimate_usd for v in videos)
        try:
            answer = ask(f"Làm mới {len(videos)} video, ước tính ≈ ${total:.4f}? [y/N] ")
        except EOFError:
            answer = ""
        if answer.strip().lower() != "y":
            print("Đã huỷ, không video nào được làm mới.")
            return 0
    done: list[str] = []
    failed: list[tuple[str, str]] = []
    spent = 0.0
    with _StopAfterCurrent() as stop:
        for i, v in enumerate(videos, 1):
            if stop.requested:
                break
            print(f"[{i}/{len(videos)}] {v.video_id} {v.title or ''}", flush=True)
            try:
                result = run(settings, v.video_id)
            except Exception as exc:  # noqa: BLE001 — ghi lại rồi chạy video sau
                failed.append((v.video_id, str(exc)))
                print(f"Lỗi: {v.video_id}: {exc}", file=sys.stderr)
                continue
            cost = result.run_cost_usd
            if v.stale_from == "source":
                meta = result.meta
                cost += audio_cost(meta.audio_minutes, meta.transcriber or settings.transcribe_model,
                                   pricing)
            spent += cost
            done.append(v.video_id)
            _review_safely(settings, v.video_id)
    skipped = len(videos) - len(done) - len(failed)
    line = f"Xong: {len(done)} thành công, {len(failed)} lỗi"
    if skipped:
        line += f", {skipped} chưa chạy (đã dừng)"
    print(line + f" · chi phí thực tế ≈ ${spent:.4f}")
    for video_id, reason in failed:
        print(f"  - {video_id}: {reason}")
    return 1 if failed else 0


def cmd_serve(settings: Settings) -> int:
    import uvicorn

    from vietsub.api import LOOPBACK_HOSTS, create_app
    from vietsub.key_store import make_key_store, missing_key_message, resolve

    if settings.host not in LOOPBACK_HOSTS:
        print(f"Lỗi: VIETSUB_HOST={settings.host!r} không phải loopback — server chỉ được chạy "
              "trên 127.0.0.1 (spec translation-jobs).", file=sys.stderr)
        return 2
    missing = settings.missing_cloud_settings()
    if missing:
        log.warning("Đồng bộ lên Cloudflare đang tắt vì cấu hình R2 thiếu: %s (xem docs/cloud-dashboard.md).",
                    ", ".join(missing))
    if not config.ENV_FILE.exists():
        log.warning("Không có %s: server chạy không có key và cấu hình trong .env. File này bị gitignore nên "
                    "worktree mới không có sẵn — chép hoặc symlink từ server/.env của repo chính.", config.ENV_FILE)
    if not settings.extension_id:
        log.warning("VIETSUB_EXTENSION_ID trống: tab Dịch vụ AI, tra từ, Voice sub và tạo file giọng sẽ bị từ chối "
                    "(403). Đặt VIETSUB_EXTENSION_ID=<ID ở chrome://extensions> trong server/.env rồi khởi động lại.")

    store = make_key_store(settings)
    if resolve(store, settings, "google") is None:  # kho key báo lỗi cũng coi như không có key (D160)
        log.warning("Voice sub và tạo file giọng chưa dùng được. %s", missing_key_message("google"))

    uvicorn.run(create_app(settings, key_store=store), host=settings.host, port=settings.port)
    return 0


def use_utf8_output() -> None:
    """In được tiếng Việt khi bảng mã mặc định không phải UTF-8 (console/pipe trên Windows, D144)."""
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):  # pytest và IDE có thể thay bằng loại khác
            stream.reconfigure(encoding="utf-8", errors=stream.errors)


def main(argv: Sequence[str] | None = None) -> int:
    use_utf8_output()
    parser = build_parser()
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    if args.command == "serve":
        return cmd_serve(config.get_settings())
    if args.command == "export":
        if bool(args.videos) == args.all:
            parser.error("export: truyền ID video hoặc --all (chỉ một trong hai)")
        try:
            ids = [parse_video_id(v) for v in args.videos]
        except InvalidVideoId as exc:
            print(f"Lỗi: {exc}", file=sys.stderr)
            return 2
        return cmd_export(config.get_settings(), ids, all_videos=args.all)
    if args.command == "cleanup-glossary":
        return cmd_cleanup_glossary(config.get_settings(), dry_run=args.dry_run)
    if args.command == "refresh-stale":
        return cmd_refresh_stale(with_keys(config.get_settings()), dry_run=args.dry_run, yes=args.yes)
    if args.command == "push":
        if bool(args.videos) == args.all:
            parser.error("push: truyền ID video hoặc --all (chỉ một trong hai)")
        try:
            ids = [parse_video_id(v) for v in args.videos]
        except InvalidVideoId as exc:
            print(f"Lỗi: {exc}", file=sys.stderr)
            return 2
        return cmd_push(config.get_settings(), ids, all_videos=args.all)
    force: str | None = None
    if args.command == "run":
        try:
            force = parse_force(args.force)
        except ValueError as exc:
            parser.error(str(exc))
    try:
        video_id = parse_video_id(args.video)
    except InvalidVideoId as exc:
        print(f"Lỗi: {exc}", file=sys.stderr)
        return 2
    settings = config.get_settings()
    if args.command == "run":
        return cmd_run(with_keys(settings), video_id, force=force)
    return cmd_review(settings, video_id)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
