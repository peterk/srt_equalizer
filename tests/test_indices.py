from datetime import timedelta

import pytest
import srt

from srt_equalizer import equalize_srt_file, load_srt, split_subtitle


@pytest.mark.parametrize("content", ["short", "one two three four five"])
def test_split_starts_at_requested_index(content):
    sub = srt.Subtitle(index=1, start=timedelta(), end=timedelta(seconds=2),
                       content=content)
    parts = split_subtitle(sub, target_chars=9, start_from_index=7)
    assert [p.index for p in parts] == list(range(7, 7 + len(parts)))
    assert parts[0].start == timedelta()
    assert parts[-1].end == sub.end


def test_equalized_file_has_contiguous_indices(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    subtitles = [
        srt.Subtitle(index=1, start=timedelta(), end=timedelta(seconds=1), content="short"),
        srt.Subtitle(index=2, start=timedelta(seconds=1), end=timedelta(seconds=3),
                     content="one two three four five"),
        srt.Subtitle(index=3, start=timedelta(seconds=3), end=timedelta(seconds=4), content="end"),
    ]
    (tmp_path / "source.srt").write_text(srt.compose(subtitles))
    equalize_srt_file("source.srt", "output.srt", 9)
    result = load_srt("output.srt")
    assert [s.index for s in result] == list(range(1, len(result) + 1))
    assert " ".join(s.content for s in result) == "short one two three four five end"
    assert result[-1].end == timedelta(seconds=4)
