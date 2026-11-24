"""Dòng lệnh `vietsub`: `run [--force[=BƯỚC]]`, `review`, `reglossary`, `export`, `push`, `serve`
(task 5.5, 8.2; add-export-dir D54; add-cloud-dashboard D90)."""

from __future__ import annotations

import argparse
import logging
import sys
import time
from collections.abc import Sequence

from vietsub import cloud, config
from vietsub.config import Settings
from vietsub.cache import STEP_OUTPUTS, VideoCache
from vietsub.export import export_video
from vietsub.fetch import VideoSource
from vietsub.ids import InvalidVideoId, parse_video_id
from vietsub.llm import LLMClient
from vietsub.pipeline import PipelineError, parse_force, reglossary, run_pipeline
from vietsub.review import ReviewError, render_review

log = logging.getLogger(__name__)

STAGE_LABELS = {
    "source": "Lấy phụ đề",
    "sentences": "Ghép câu",
    "glossary": "Tạo glossary",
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
        help="làm lại từ bước: source | glossary | translation | cues (không ghi bước = glossary)",
    )
    review = sub.add_parser("review", help="tạo lại review.md từ cache (không tốn phí)")
    review.add_argument("video", help="URL hoặc ID video YouTube")
    regl = sub.add_parser("reglossary", help="áp lại glossary ghi đè cho video đã dịch (không tốn phí)")
    regl.add_argument("video", help="URL hoặc ID video YouTube")
    export = sub.add_parser(
        "export", help="xuất en.srt, vi.srt, cues.json của video đã dịch ra thư mục xuất (không tốn phí)"
    )
    export.add_argument("videos", nargs="*", metavar="video", help="URL hoặc ID video YouTube")
    export.add_argument("--all", action="store_true", help="mọi video đã có cues.json trong cache")
    push = sub.add_parser(
        "push", help="đồng bộ lại en.srt, vi.srt, cues.json và danh sách video lên Cloudflare R2 (không tốn phí)"
    )
    push.add_argument("videos", nargs="*", metavar="video", help="URL hoặc ID video YouTube")
    push.add_argument("--all", action="store_true", help="mọi video đã có cues.json trong cache")
    sub.add_parser("serve", help="chạy server local cho Chrome extension")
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


def cmd_reglossary(settings: Settings, video_id: str) -> int:
    try:
        result = reglossary(settings, video_id)
    except PipelineError as exc:
        print(f"Lỗi: {exc}", file=sys.stderr)
        return 1
    n_terms = sum(1 for c in result.cues if c.terms)
    print(f"Đã áp lại glossary ({len(result.glossary)} mục) cho {video_id}: {n_terms} cue có thuật ngữ.")
    _review_safely(settings, video_id)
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
    """Đồng bộ lại lên R2 (D90): ba file của từng video có `cues.json`, rồi `index.json` một lần.

    Chỉ đọc cache, không gọi dịch vụ trả phí, không xoá object nào trên R2."""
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


def cmd_serve(settings: Settings) -> int:
    import uvicorn

    from vietsub.api import LOOPBACK_HOSTS, create_app

    if settings.host not in LOOPBACK_HOSTS:
        print(f"Lỗi: VIETSUB_HOST={settings.host!r} không phải loopback — server chỉ được chạy "
              "trên 127.0.0.1 (spec translation-jobs).", file=sys.stderr)
        return 2
    missing = settings.missing_cloud_settings()
    if missing:
        log.warning("Đồng bộ lên Cloudflare đang tắt vì cấu hình R2 thiếu: %s (xem docs/cloud-dashboard.md).",
                    ", ".join(missing))
    # Không cần VIETSUB_EXTENSION_ID cho extension: service worker có host_permissions không bị
    # CORS chặn (design D15). CORS chỉ còn tác dụng chặn trang web thường đọc phản hồi.

    uvicorn.run(create_app(settings), host=settings.host, port=settings.port)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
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
        return cmd_run(settings, video_id, force=force)
    if args.command == "reglossary":
        return cmd_reglossary(settings, video_id)
    return cmd_review(settings, video_id)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
