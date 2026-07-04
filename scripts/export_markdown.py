#!/usr/bin/env python3
import argparse
import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Optional


ILLEGAL_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
HASHTAG_RE = re.compile(r"#([^\s#]+)")
VIDEO_SUFFIXES = {".mp4", ".mov", ".m4v", ".webm", ".flv", ".mkv"}
SUBTITLE_SUFFIXES = (".txt", ".srt", ".vtt", ".json")
DEFAULT_DOWNLOAD_ROOT = Path("/Users/liweiye/Downloads/视频素材/渣男语录素材")
DEFAULT_OUTPUT_DIR = Path("/Users/liweiye/IdeaProjects/MD/知识库/抖音文案库/渣男语录")


@dataclass
class ExportRecord:
    aweme_id: str
    title: str
    tags: list[str]
    author: str
    publish_time: str
    source_url: str
    item_dir: Path
    video_path: Optional[Path]
    metadata_path: Optional[Path]


def safe_filename(value: str, fallback: str = "untitled") -> str:
    cleaned = ILLEGAL_FILENAME_CHARS.sub("_", value).strip(" ._")
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned or fallback


def strip_hashtags(text: str) -> str:
    without_tags = HASHTAG_RE.sub("", text or "")
    return re.sub(r"\s+", " ", without_tags).strip()


def extract_tags(metadata: dict[str, Any], title: str = "") -> list[str]:
    tags: list[str] = []

    def add_tag(raw: Any) -> None:
        tag = str(raw or "").strip().lstrip("#")
        if tag and tag not in tags:
            tags.append(tag)

    for item in metadata.get("text_extra") or []:
        if isinstance(item, dict):
            add_tag(item.get("hashtag_name"))

    for text in (metadata.get("desc") or "", title or ""):
        for tag in HASHTAG_RE.findall(str(text)):
            add_tag(tag)

    return tags


def format_tags(tags: Iterable[str]) -> str:
    formatted = [f"#{tag.lstrip('#')}" for tag in tags if str(tag).strip()]
    return " ".join(formatted)


def format_timestamp(value: Any) -> str:
    if value in (None, ""):
        return ""
    try:
        timestamp = int(value)
    except (TypeError, ValueError):
        return str(value)
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")


def load_json(path: Path) -> dict[str, Any]:
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def parse_metadata_json(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if not raw:
        return {}
    try:
        loaded = json.loads(str(raw))
    except (TypeError, ValueError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def author_from_metadata(metadata: dict[str, Any], fallback: str = "") -> str:
    author = metadata.get("author")
    if isinstance(author, dict):
        return str(author.get("nickname") or fallback or "").strip()
    return fallback


def source_url_from_metadata(metadata: dict[str, Any], aweme_id: str = "") -> str:
    for key in ("share_url", "url"):
        value = str(metadata.get(key) or "").strip()
        if value:
            return value
    if aweme_id:
        return f"https://www.douyin.com/video/{aweme_id}"
    return ""


def find_video_path(item_dir: Path, aweme_id: str = "") -> Optional[Path]:
    if not item_dir.exists():
        return None
    candidates = sorted(
        path
        for path in item_dir.iterdir()
        if path.is_file() and path.suffix.lower() in VIDEO_SUFFIXES
    )
    if aweme_id:
        for path in candidates:
            if aweme_id in path.stem:
                return path
    return candidates[0] if candidates else None


def build_record_from_metadata(
    metadata: dict[str, Any],
    *,
    item_dir: Path,
    metadata_path: Optional[Path] = None,
    db_title: str = "",
    db_author: str = "",
    db_create_time: Any = None,
) -> Optional[ExportRecord]:
    aweme_id = str(metadata.get("aweme_id") or "").strip()
    raw_title = str(metadata.get("desc") or db_title or aweme_id or "untitled").strip()
    title = strip_hashtags(raw_title) or raw_title or aweme_id or "untitled"
    tags = extract_tags(metadata, raw_title)
    author = author_from_metadata(metadata, db_author)
    publish_time = format_timestamp(metadata.get("create_time") or db_create_time)
    source_url = source_url_from_metadata(metadata, aweme_id)
    video_path = find_video_path(item_dir, aweme_id)
    return ExportRecord(
        aweme_id=aweme_id,
        title=title,
        tags=tags,
        author=author,
        publish_time=publish_time,
        source_url=source_url,
        item_dir=item_dir,
        video_path=video_path,
        metadata_path=metadata_path,
    )


def records_from_db(db_path: Path) -> list[ExportRecord]:
    if not db_path.exists():
        return []
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT aweme_id, title, author_name, create_time, file_path, metadata
            FROM aweme
            WHERE file_path IS NOT NULL AND file_path != ''
            ORDER BY download_time ASC, aweme_id ASC
            """
        ).fetchall()
    except sqlite3.DatabaseError:
        return []
    finally:
        conn.close()

    records: list[ExportRecord] = []
    for row in rows:
        metadata = parse_metadata_json(row["metadata"])
        if not metadata:
            metadata = {
                "aweme_id": row["aweme_id"],
                "desc": row["title"],
                "create_time": row["create_time"],
            }
        record = build_record_from_metadata(
            metadata,
            item_dir=Path(row["file_path"]),
            db_title=row["title"] or "",
            db_author=row["author_name"] or "",
            db_create_time=row["create_time"],
        )
        if record:
            records.append(record)
    return records


def records_from_metadata_files(download_root: Path) -> list[ExportRecord]:
    if not download_root.exists():
        return []
    records: list[ExportRecord] = []
    for metadata_path in sorted(download_root.rglob("*_data.json")):
        metadata = load_json(metadata_path)
        if not metadata:
            continue
        record = build_record_from_metadata(
            metadata,
            item_dir=metadata_path.parent,
            metadata_path=metadata_path,
        )
        if record:
            records.append(record)
    return records


def merge_records(primary: list[ExportRecord], fallback: list[ExportRecord]) -> list[ExportRecord]:
    merged: list[ExportRecord] = []
    seen: set[str] = set()
    for record in primary + fallback:
        key = record.aweme_id or str(record.item_dir.resolve())
        if key in seen:
            continue
        seen.add(key)
        merged.append(record)
    return merged


def strip_srt_vtt_timing(text: str) -> str:
    lines: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.upper() == "WEBVTT":
            continue
        if stripped.isdigit():
            continue
        if "-->" in stripped:
            continue
        lines.append(stripped)
    return "\n".join(lines).strip()


def extract_copy_text_from_json(payload: dict[str, Any]) -> str:
    text = payload.get("text")
    if isinstance(text, str) and text.strip():
        return text.strip()

    segments = payload.get("segments")
    if isinstance(segments, list):
        parts = [
            str(item.get("text") or "").strip()
            for item in segments
            if isinstance(item, dict) and str(item.get("text") or "").strip()
        ]
        if parts:
            return "\n".join(parts)
    return ""


def read_subtitle_text(path: Path) -> str:
    if path.suffix.lower() == ".json":
        return extract_copy_text_from_json(load_json(path))
    try:
        text = path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""
    if path.suffix.lower() in {".srt", ".vtt"}:
        return strip_srt_vtt_timing(text)
    return text


def subtitle_candidates(record: ExportRecord, subtitle_dirs: list[Path]) -> list[Path]:
    stems: list[str] = []
    if record.video_path:
        stems.append(record.video_path.stem)
    if record.aweme_id:
        stems.append(record.aweme_id)
    if record.metadata_path:
        stems.append(record.metadata_path.stem.replace("_data", ""))

    search_dirs = [record.item_dir] + subtitle_dirs
    candidates: list[Path] = []
    for directory in search_dirs:
        if not directory.exists():
            continue
        for stem in stems:
            for suffix in SUBTITLE_SUFFIXES:
                candidate = directory / f"{stem}{suffix}"
                if candidate.exists() and candidate not in candidates:
                    candidates.append(candidate)
        if record.aweme_id:
            for suffix in SUBTITLE_SUFFIXES:
                for candidate in sorted(directory.glob(f"*{record.aweme_id}*{suffix}")):
                    if candidate.name.endswith("_data.json") or candidate.name.endswith("_comments.json"):
                        continue
                    if candidate not in candidates:
                        candidates.append(candidate)
    return candidates


def find_copy_text(record: ExportRecord, subtitle_dirs: list[Path]) -> str:
    for candidate in subtitle_candidates(record, subtitle_dirs):
        text = read_subtitle_text(candidate)
        if text:
            return text
    return "文案待转写"


def render_markdown(record: ExportRecord, copy_text: str) -> str:
    content = [
        f"# {record.title}",
        "",
        f"话题：{format_tags(record.tags)}",
        "",
        copy_text or "文案待转写",
    ]
    notes = []
    if record.source_url:
        notes.append(f"来源链接：{record.source_url}")
    if record.author:
        notes.append(f"作者：{record.author}")
    if record.publish_time:
        notes.append(f"发布时间：{record.publish_time}")
    if record.video_path:
        notes.append(f"本地视频：{record.video_path}")
    if notes:
        content.extend(["", "---", "", *notes])
    return "\n".join(content) + "\n"


def output_path_for(record: ExportRecord, output_dir: Path) -> Path:
    base = safe_filename(record.title)
    suffix = f"_{record.aweme_id}" if record.aweme_id else ""
    filename = safe_filename(f"{base}{suffix}.md")
    return output_dir / filename


def export_markdown(
    *,
    db_path: Path,
    download_root: Path,
    output_dir: Path,
    subtitle_dirs: list[Path],
) -> list[Path]:
    records = merge_records(records_from_db(db_path), records_from_metadata_files(download_root))
    output_dir.mkdir(parents=True, exist_ok=True)

    written: list[Path] = []
    for record in records:
        copy_text = find_copy_text(record, subtitle_dirs)
        path = output_path_for(record, output_dir)
        path.write_text(render_markdown(record, copy_text), encoding="utf-8")
        written.append(path)
    return written


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export downloaded Douyin metadata to Markdown.")
    parser.add_argument("--db", default="dy_downloader.db", help="SQLite database path")
    parser.add_argument(
        "--download-root",
        default=str(DEFAULT_DOWNLOAD_ROOT),
        help="Downloaded directory",
    )
    parser.add_argument(
        "--output",
        default=str(DEFAULT_OUTPUT_DIR),
        help="Markdown output directory",
    )
    parser.add_argument(
        "--subtitle-dir",
        action="append",
        default=[],
        help="Extra subtitle/transcript directory; can be repeated",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    written = export_markdown(
        db_path=Path(args.db),
        download_root=Path(args.download_root),
        output_dir=Path(args.output),
        subtitle_dirs=[Path(value) for value in args.subtitle_dir],
    )
    print(f"Exported {len(written)} markdown file(s) to {Path(args.output).resolve()}")


if __name__ == "__main__":
    main()
