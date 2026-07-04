import json
import sqlite3
from datetime import datetime
from pathlib import Path

from scripts.export_markdown import (
    DEFAULT_DOWNLOAD_ROOT,
    DEFAULT_OUTPUT_DIR,
    export_markdown,
    extract_copy_text_from_json,
    safe_filename,
)


def create_aweme_db(db_path: Path, item_dir: Path, metadata: dict) -> None:
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        CREATE TABLE aweme (
            aweme_id TEXT UNIQUE NOT NULL,
            aweme_type TEXT NOT NULL,
            title TEXT,
            author_id TEXT,
            author_name TEXT,
            create_time INTEGER,
            download_time INTEGER,
            file_path TEXT,
            metadata TEXT
        )
        """
    )
    conn.execute(
        """
        INSERT INTO aweme (
            aweme_id, aweme_type, title, author_id, author_name,
            create_time, download_time, file_path, metadata
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "1234567890123456789",
            "video",
            "这里是视频标题 #情感 #对话",
            "author-1",
            "作者甲",
            1712320496,
            1712320555,
            str(item_dir),
            json.dumps(metadata, ensure_ascii=False),
        ),
    )
    conn.commit()
    conn.close()


def test_safe_filename_removes_illegal_characters():
    assert safe_filename('a/b\\c:d*e?f"g<h>i|j.md') == "a_b_c_d_e_f_g_h_i_j.md"


def test_default_paths_point_to_material_and_markdown_library():
    assert DEFAULT_DOWNLOAD_ROOT == Path("/Users/liweiye/Downloads/视频素材/渣男语录素材")
    assert DEFAULT_OUTPUT_DIR == Path("/Users/liweiye/IdeaProjects/MD/知识库/抖音文案库/渣男语录")


def test_extract_copy_text_from_json_common_shapes():
    assert extract_copy_text_from_json({"text": "第一句"}) == "第一句"
    assert extract_copy_text_from_json({"segments": [{"text": "第一句"}, {"text": "第二句"}]}) == (
        "第一句\n第二句"
    )


def test_export_markdown_reads_database_metadata_and_matching_subtitle(tmp_path):
    download_root = tmp_path / "Downloaded"
    item_dir = download_root / "作者甲" / "post" / "作品目录"
    item_dir.mkdir(parents=True)
    video_path = item_dir / "2024-04-05_这里是视频标题_1234567890123456789.mp4"
    video_path.write_bytes(b"video")
    video_path.with_suffix(".txt").write_text("这里是识别出来的视频文案内容。", encoding="utf-8")

    metadata = {
        "aweme_id": "1234567890123456789",
        "desc": "这里是视频标题 #情感 #对话",
        "create_time": 1712320496,
        "share_url": "https://www.douyin.com/video/1234567890123456789",
        "text_extra": [
            {"hashtag_name": "情感"},
            {"hashtag_name": "对话"},
            {"hashtag_name": "情感"},
        ],
        "author": {"nickname": "作者甲"},
    }
    db_path = tmp_path / "dy_downloader.db"
    create_aweme_db(db_path, item_dir, metadata)

    output_dir = tmp_path / "exports" / "markdown"
    written = export_markdown(
        db_path=db_path,
        download_root=download_root,
        output_dir=output_dir,
        subtitle_dirs=[],
    )

    assert len(written) == 1
    content = written[0].read_text(encoding="utf-8")
    publish_time = datetime.fromtimestamp(1712320496).strftime("%Y-%m-%d %H:%M:%S")
    assert content == (
        "# 这里是视频标题\n\n"
        "话题：#情感 #对话\n\n"
        "这里是识别出来的视频文案内容。\n\n"
        "---\n\n"
        "来源链接：https://www.douyin.com/video/1234567890123456789\n"
        "作者：作者甲\n"
        f"发布时间：{publish_time}\n"
        f"本地视频：{video_path}\n"
    )


def test_export_markdown_falls_back_to_metadata_files_and_placeholder_copy(tmp_path):
    download_root = tmp_path / "Downloaded"
    item_dir = download_root / "作者乙" / "post" / "作品目录"
    item_dir.mkdir(parents=True)
    video_path = item_dir / "标题_998877665544332211.mp4"
    video_path.write_bytes(b"video")
    (item_dir / "标题_998877665544332211_data.json").write_text(
        json.dumps(
            {
                "aweme_id": "998877665544332211",
                "desc": "没有字幕的标题 #反转",
                "share_url": "https://www.douyin.com/video/998877665544332211",
                "author": {"nickname": "作者乙"},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    written = export_markdown(
        db_path=tmp_path / "missing.db",
        download_root=download_root,
        output_dir=tmp_path / "exports" / "markdown",
        subtitle_dirs=[],
    )

    assert len(written) == 1
    content = written[0].read_text(encoding="utf-8")
    assert content.startswith("# 没有字幕的标题\n\n话题：#反转\n\n文案待转写\n\n---\n\n")
    assert f"本地视频：{video_path}\n" in content
