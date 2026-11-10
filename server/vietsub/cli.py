"""Dòng lệnh `vietsub` (task 5.5 — phần Phase 1: `run`, `review`)."""

from __future__ import annotations

import argparse
import logging
import sys
import time
from collections.abc import Sequence

from vietsub import config
from vietsub.config import Settings
from vietsub.fetch import VideoSource
from vietsub.ids import InvalidVideoId, parse_video_id
from vietsub.llm import LLMClient
from vietsub.pipeline import PipelineError, run_pipeline
from vietsub.review import ReviewError, render_review

STAGE_LABELS = {
    "source": "Lấy phụ đề",
    "sentences": "Ghép câu",
    "glossary": "Tạo glossary",
    "translation": "Dịch",
    "done": "Xong",
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="vietsub", description="Tạo phụ đề tiếng Việt cho video YouTube tiếng Anh."
    )
    sub = parser.add_subparsers(dest="command", required=True, metavar="<lệnh>")
    run = sub.add_parser("run", help="chạy pipeline cho một video, rồi tạo review.md")
    run.add_argument("video", help="URL hoặc ID video YouTube")
    review = sub.add_parser("review", help="tạo lại review.md từ cache (không tốn phí)")
    review.add_argument("video", help="URL hoặc ID video YouTube")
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
    llm: LLMClient | None = None,
    source: VideoSource | None = None,
) -> int:
    started = time.monotonic()
    try:
        result = run_pipeline(settings, video_id, llm=llm, source=source, on_progress=_Progress())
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


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    try:
        video_id = parse_video_id(args.video)
    except InvalidVideoId as exc:
        print(f"Lỗi: {exc}", file=sys.stderr)
        return 2
    settings = config.get_settings()
    if args.command == "run":
        return cmd_run(settings, video_id)
    return cmd_review(settings, video_id)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
