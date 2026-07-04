from pathlib import Path

from scripts import transcribe_and_export


class FakeTranscriber:
    def __init__(self):
        self.calls = []

    def transcribe(self, video_path: Path) -> str:
        self.calls.append(video_path)
        return f"转写结果：{video_path.stem}"


def test_transcribe_missing_txt_and_skip_existing(tmp_path, monkeypatch):
    video_dir = tmp_path / "Downloaded" / "作者" / "作品"
    video_dir.mkdir(parents=True)
    existing_video = video_dir / "已有文案.mp4"
    existing_video.write_bytes(b"video")
    existing_video.with_suffix(".txt").write_text("旧文案", encoding="utf-8")
    new_video = video_dir / "新视频.mp4"
    new_video.write_bytes(b"video")

    export_calls = []

    def fake_export_markdown(*, db_path, download_root, output_dir, subtitle_dirs):
        export_calls.append(
            {
                "db_path": db_path,
                "download_root": download_root,
                "output_dir": output_dir,
                "subtitle_dirs": subtitle_dirs,
            }
        )
        return [output_dir / "新视频.md"]

    monkeypatch.setattr(transcribe_and_export, "export_markdown", fake_export_markdown)
    transcriber = FakeTranscriber()

    result = transcribe_and_export.transcribe_and_export(
        download_root=tmp_path / "Downloaded",
        output_dir=tmp_path / "md",
        db_path=tmp_path / "dy_downloader.db",
        transcriber=transcriber,
    )

    assert transcriber.calls == [new_video]
    assert new_video.with_suffix(".txt").read_text(encoding="utf-8") == "转写结果：新视频"
    assert existing_video.with_suffix(".txt").read_text(encoding="utf-8") == "旧文案"
    assert result.transcribed == [new_video.with_suffix(".txt")]
    assert result.skipped == [existing_video]
    assert result.markdown_files == [tmp_path / "md" / "新视频.md"]
    assert export_calls == [
        {
            "db_path": tmp_path / "dy_downloader.db",
            "download_root": tmp_path / "Downloaded",
            "output_dir": tmp_path / "md",
            "subtitle_dirs": [],
        }
    ]


def test_transcribe_limit_only_processes_first_missing_video(tmp_path, monkeypatch):
    video_dir = tmp_path / "Downloaded"
    video_dir.mkdir()
    first = video_dir / "a.mp4"
    second = video_dir / "b.mp4"
    first.write_bytes(b"video")
    second.write_bytes(b"video")
    monkeypatch.setattr(transcribe_and_export, "export_markdown", lambda **kwargs: [])

    transcriber = FakeTranscriber()
    result = transcribe_and_export.transcribe_and_export(
        download_root=video_dir,
        output_dir=tmp_path / "md",
        db_path=tmp_path / "dy_downloader.db",
        transcriber=transcriber,
        limit=1,
    )

    assert transcriber.calls == [first]
    assert result.transcribed == [first.with_suffix(".txt")]
    assert not second.with_suffix(".txt").exists()


def test_transcribe_writes_simplified_chinese_when_converter_available(tmp_path, monkeypatch):
    video_dir = tmp_path / "Downloaded"
    video_dir.mkdir()
    video = video_dir / "demo.mp4"
    video.write_bytes(b"video")
    monkeypatch.setattr(transcribe_and_export, "export_markdown", lambda **kwargs: [])
    monkeypatch.setattr(transcribe_and_export, "to_simplified_chinese", lambda text: "我答应了老板")

    class TraditionalTranscriber:
        def transcribe(self, video_path: Path) -> str:
            return "我答應了老闆"

    transcribe_and_export.transcribe_and_export(
        download_root=video_dir,
        output_dir=tmp_path / "md",
        db_path=tmp_path / "dy_downloader.db",
        transcriber=TraditionalTranscriber(),
    )

    assert video.with_suffix(".txt").read_text(encoding="utf-8") == "我答应了老板"
