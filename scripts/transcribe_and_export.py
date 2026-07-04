#!/usr/bin/env python3
import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.export_markdown import (
    DEFAULT_DOWNLOAD_ROOT,
    DEFAULT_OUTPUT_DIR,
    VIDEO_SUFFIXES,
    export_markdown,
)


DEFAULT_DB_PATH = Path("dy_downloader.db")
DEFAULT_MODEL = "small"
_OPENCC_CONVERTER = None
_OPENCC_AVAILABLE: bool | None = None


class Transcriber(Protocol):
    def transcribe(self, video_path: Path) -> str:
        ...


@dataclass
class TranscribeExportResult:
    transcribed: list[Path]
    skipped: list[Path]
    markdown_files: list[Path]


class FasterWhisperTranscriber:
    def __init__(self, model: str = DEFAULT_MODEL):
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise RuntimeError(
                "缺少 faster-whisper 运行库。请先运行：\n"
                "  source .venv/bin/activate\n"
                "  pip install faster-whisper\n\n"
                "这会安装转写运行库；已存在的 Hugging Face 模型缓存会被复用。"
            ) from exc

        # local_files_only=True makes the cache behaviour explicit: reuse local
        # model files and fail fast instead of silently downloading a new model.
        self.model = WhisperModel(model, device="auto", compute_type="int8", local_files_only=True)

    def transcribe(self, video_path: Path) -> str:
        segments, _info = self.model.transcribe(str(video_path), vad_filter=True)
        lines = [segment.text.strip() for segment in segments if segment.text.strip()]
        return "\n".join(lines).strip()


def to_simplified_chinese(text: str) -> str:
    global _OPENCC_AVAILABLE, _OPENCC_CONVERTER
    if not text:
        return text
    if _OPENCC_AVAILABLE is False:
        return text
    if _OPENCC_CONVERTER is None:
        try:
            from opencc import OpenCC

            _OPENCC_CONVERTER = OpenCC("t2s")
            _OPENCC_AVAILABLE = True
        except Exception:
            _OPENCC_AVAILABLE = False
            return text
    return _OPENCC_CONVERTER.convert(text)


def find_videos(download_root: Path) -> list[Path]:
    if not download_root.exists():
        return []
    return sorted(
        path
        for path in download_root.rglob("*")
        if path.is_file() and path.suffix.lower() in VIDEO_SUFFIXES
    )


def transcript_path_for(video_path: Path) -> Path:
    return video_path.with_suffix(".txt")


def transcribe_missing_videos(
    *,
    download_root: Path,
    transcriber: Transcriber,
    limit: int = 0,
) -> tuple[list[Path], list[Path]]:
    transcribed: list[Path] = []
    skipped: list[Path] = []
    for video_path in find_videos(download_root):
        txt_path = transcript_path_for(video_path)
        if txt_path.exists() and txt_path.read_text(encoding="utf-8").strip():
            skipped.append(video_path)
            continue
        text = to_simplified_chinese(transcriber.transcribe(video_path).strip())
        txt_path.write_text(text or "文案待转写", encoding="utf-8")
        transcribed.append(txt_path)
        if limit and len(transcribed) >= limit:
            break
    return transcribed, skipped


def transcribe_and_export(
    *,
    download_root: Path = DEFAULT_DOWNLOAD_ROOT,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    db_path: Path = DEFAULT_DB_PATH,
    transcriber: Transcriber,
    limit: int = 0,
) -> TranscribeExportResult:
    transcribed, skipped = transcribe_missing_videos(
        download_root=download_root,
        transcriber=transcriber,
        limit=limit,
    )
    markdown_files = export_markdown(
        db_path=db_path,
        download_root=download_root,
        output_dir=output_dir,
        subtitle_dirs=[],
    )
    return TranscribeExportResult(
        transcribed=transcribed,
        skipped=skipped,
        markdown_files=markdown_files,
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Transcribe downloaded Douyin videos with local faster-whisper and export Markdown."
    )
    parser.add_argument("--download-root", default=str(DEFAULT_DOWNLOAD_ROOT))
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT_DIR))
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH))
    parser.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        help="faster-whisper model name or local model path; default reuses cached small model",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Maximum number of missing transcripts to create in this run; 0 means all",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    result = transcribe_and_export(
        download_root=Path(args.download_root),
        output_dir=Path(args.output),
        db_path=Path(args.db),
        transcriber=FasterWhisperTranscriber(args.model),
        limit=max(0, int(args.limit or 0)),
    )
    print(f"Transcribed {len(result.transcribed)} video(s)")
    print(f"Skipped {len(result.skipped)} already-transcribed video(s)")
    print(f"Exported {len(result.markdown_files)} markdown file(s) to {Path(args.output).resolve()}")


if __name__ == "__main__":
    main()
