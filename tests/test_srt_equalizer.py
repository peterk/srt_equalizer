import datetime
import pickle
from pathlib import Path

import pytest
import srt
from srt_equalizer.srt_equalizer import *

def test_path_validation_security():
    """Test path validation security measures"""
    # Test path traversal attempts
    with pytest.raises(ValueError):
        validate_file_path('../../etc/passwd')
        
    with pytest.raises(ValueError):
        validate_file_path('/valid/path/../../etc/passwd')

    # Test non-existent file handling
    with pytest.raises(FileNotFoundError):
        load_srt("non_existent.srt")
    



def test_load_srt():
    """Test loading of an SRT file and parsing into subtitle items"""
    subs = load_srt("tests/gwb.srt")
    assert len(subs) == 101


def test_load_srt_file_not_found():
    """Test file missing error."""
    with pytest.raises(Exception):
        subs = load_srt("notavailable.srt")


def test_split_subtitle():
    """Test split subtitle."""
    sub = srt.Subtitle(
        index=1,
        start=datetime.timedelta(seconds=0, milliseconds=0),
        end=datetime.timedelta(seconds=1, milliseconds=0),
        content="A string with more than 40 characters that should be split into several smaller ones.",
    )
    s = split_subtitle(sub, 42)

    # check that the line is split after "characters"
    assert len(s[0].content) == 37

    # assert that fragment two is correct
    assert s[1].content == "that should be split into several smaller"

    # assert that fragment two is correct
    assert s[2].content == "ones."

    # check fragment timing
    assert s[2].end == sub.end


@pytest.mark.parametrize(
    "content,expected_punct_quote",
    [
        ('"Hello world!" Zangemann exclaimed and then he kept working.', '!"'),
        ("'Hello world!' Zangemann exclaimed and then he kept working.", "!'"),
        ("“Hello world!” Zangemann exclaimed and then he kept working.", "!”"),
        ("‘Hello world!’ Zangemann exclaimed and then he kept working.", "!’"),
    ],
)
def test_split_subtitle_punctuation_keeps_quotes_with_punctuation(content, expected_punct_quote):
    sub = srt.Subtitle(
        index=1,
        start=datetime.timedelta(seconds=0, milliseconds=0),
        end=datetime.timedelta(seconds=1, milliseconds=0),
        content=content,
    )

    s = split_subtitle(sub, 25, method="punctuation")

    reconstructed = " ".join([x.content for x in s])
    assert sub.content == reconstructed

    assert any(expected_punct_quote in x.content for x in s)

    closing_quotes = {'"', "'", "”", "’"}
    for prev, curr in zip(s, s[1:]):
        assert not (prev.content.endswith(("!", "?", ".")) and curr.content[:1] in closing_quotes)


@pytest.mark.parametrize(
    "content,expected_punct_quote,closing_quote",
    [
        # French/Spanish guillemets (closing with »)
        ("«Bonjour le monde!» Zangemann a dit et puis il a travaillé.", "!»", "»"),
        # Single guillemet (closing with ›)
        ("‹Bonjour le monde!› Zangemann a dit et puis il a travaillé.", "!›", "›"),
        # German inverted guillemets (closing with «)
        ("»Hallo Welt!« Zangemann rief und machte sich an die Arbeit.", "!«", "«"),
        # German single inverted guillemet (closing with ‹)
        ("›Hallo Welt!‹ Zangemann rief und machte sich an die Arbeit.", "!‹", "‹"),
        # German low-9 double quote (closing with ")
        ('„Hallo Welt!" Zangemann rief und machte sich an die Arbeit.', '!"', '"'),
        # German low-9 single quote (closing with ')
        ("‚Hallo Welt!' Zangemann rief und machte sich an die Arbeit.", "!'", "'"),
        # Left double curly quote used as closing (rare but possible)
        ('«Hello world!" Zangemann exclaimed and then he kept working.', '!"', '"'),
        # Left single curly quote used as closing (rare but possible)
        ("‹Hello world!' Zangemann exclaimed and then he kept working.", "!'", "'"),
    ],
)
def test_split_subtitle_punctuation_keeps_latin_quotes_with_punctuation(content, expected_punct_quote, closing_quote):
    """Test that punctuation splitting handles various Latin language quotation marks."""
    sub = srt.Subtitle(
        index=1,
        start=datetime.timedelta(seconds=0, milliseconds=0),
        end=datetime.timedelta(seconds=1, milliseconds=0),
        content=content,
    )

    s = split_subtitle(sub, 25, method="punctuation")

    reconstructed = " ".join([x.content for x in s])
    assert sub.content == reconstructed

    assert any(expected_punct_quote in x.content for x in s), (
        f"Expected '{expected_punct_quote}' to appear in one chunk, got: {[x.content for x in s]}"
    )

    for prev, curr in zip(s, s[1:]):
        assert not (prev.content.endswith(("!", "?", ".")) and curr.content.startswith(closing_quote)), (
            f"Split incorrectly between punctuation and closing quote: '{prev.content}' | '{curr.content}'"
        )


@pytest.mark.parametrize("method", ["greedy", "halving", "punctuation"])
@pytest.mark.parametrize("content,expected", [
    ("今天下雨，明天放晴。", ["今天下雨，", "明天放晴。"]),
    ("本当?今日は晴れ。", ["本当?", "今日は晴れ。"]),
    ("「雨だ！」明日は晴れ。", ["「雨だ！」", "明日は晴れ。"]),
    ("今日は晴れ「やった！」", ["今日は晴れ", "「やった！」"]),
    ("今天下雨了！？晴天。", ["今天下雨", "了！？晴天。"]),
    ("あいうえおは\u3099なな。", ["あいうえお", "は\u3099なな。"]),
    ("値段1,000円", ["値段", "1,000円"]),
    ("今日の本《星》です", ["今日の本", "《星》です"]),
    ("最新ソフトウェアです", ["最新", "ソフトウェア", "です"]),
])
def test_split_unspaced_subtitles(content, expected, method):
    sub = srt.Subtitle(index=1, start=datetime.timedelta(seconds=1),
                       end=datetime.timedelta(seconds=8), content=content)

    parts = split_subtitle(sub, 6, method=method)

    assert [part.content for part in parts] == expected
    assert parts[0].start == sub.start
    assert all(a.end == b.start for a, b in zip(parts, parts[1:]))
    assert parts[-1].end == sub.end


@pytest.mark.parametrize("content,limit,expected", [
    ("風が吹いている", 6, ["風が吹い", "ている"]),
    ("あいうえおかきくけこさしすせそ", 6, ["あいうえお", "かきくけこ", "さしすせそ"]),
    ("約1,000円", 5, ["約", "1,000", "円"]),
])
def test_halving_balances_cjk_subtitles(content, limit, expected):
    sub = srt.Subtitle(index=1, start=datetime.timedelta(),
                       end=datetime.timedelta(seconds=7), content=content)
    parts = split_subtitle(sub, limit, method="halving")
    assert [part.content for part in parts] == expected


def test_split_subtitle_halving():
    """Test split subtitle."""
    sub = srt.Subtitle(
        index=1,
        start=datetime.timedelta(seconds=0, milliseconds=0),
        end=datetime.timedelta(seconds=1, milliseconds=0),
        content="A string with more than 40 characters that should be split into several smaller ones.",
    )
    s = split_subtitle(sub, 42, method="halving")

    reconstructed = " ".join([x.content for x in s])
    assert sub.content == reconstructed

    assert s[0].content == "A string with more than 40 characters that"
    assert s[1].content == "should be split into several smaller ones."

    # check fragment timing
    assert s[1].end == sub.end


def test_whisper_result_to_srt():
    """Test conversion of whisper result timecoded subtitles to srt items."""

    # Load example whipser result from pickle
    whisper_result = dict()

    with open("tests/whisper_result_example.pkl", "rb") as file:
        whisper_result = pickle.load(file)

    # check that fractional seconds are converted correctly
    segments = whisper_result["segments"]
    subs = whisper_result_to_srt(segments)

    assert subs[0].start == datetime.timedelta(microseconds=123000)
    assert subs[0].end == datetime.timedelta(seconds=10, microseconds=789000)


def test_split_subtitle_punctuation():
    """Test split subtitle."""
    sub = srt.Subtitle(
        index=1,
        start=datetime.timedelta(seconds=0, milliseconds=0),
        end=datetime.timedelta(seconds=1, milliseconds=0),
        content="A string with more than 40 characters! This should be split into several, smaller ones.",
    )
    s = split_subtitle(sub, 42, method="punctuation")

    reconstructed = " ".join([x.content for x in s])
    assert sub.content == reconstructed

    assert s[0].content == "A string with more than 40 characters!"
    assert s[1].content == "This should be split into several,"
    assert s[2].content == "smaller ones."

    # check fragment timing
    assert s[2].end == sub.end

@pytest.mark.parametrize("sentence,expected", [
    ("Supercalifragilistic is long", ["Supercalifragilistic", "is long"]),
    ("자유소프트웨어는가격이아니라", ["자유소프트웨어는가격이아니라"]),
])
def test_split_greedy_never_returns_empty_chunks(sentence, expected):
    assert split_greedy(sentence, 10) == expected


# Examples from issue #25 (CC-BY-SA-4.0, Ada & Zangemann).
JA_PARAGRAPH = (
    "フリーソフトウェアとは、ソフトウェアと共に得られる権利のことであり、価格のことではありません。"
    "同様に、フリーカルチャーライセンスで書籍を出版しても、その書籍や電子書籍を無償で入手する権利が"
    "あるわけではありません。それは、先ほど説明した権利を得られることを意味し、それによって社会が"
    "この書籍からさらに恩恵を受けられるようになります。そしてあらゆる文化的作品もそうあるべきだと"
    "考えています。")
ZH_PARAGRAPH = (
    "自由软件关乎的是你在使用软件时获得的自由，而不是价格。同样地，以自由文化许可证出版一本书，"
    "并不代表你就有权免费获得这本书的纸质版或电子版。它意味着你获得了前面所述的那些权利——"
    "这些权利能让社会从这本书中获得更多益处，就像所有文化作品应当做到的那样。")


@pytest.mark.parametrize("text", [JA_PARAGRAPH, ZH_PARAGRAPH])
@pytest.mark.parametrize("limit", [12, 16, 20, 42])
def test_split_cjk_paragraphs(text, limit):
    greedy = split_cjk(text, limit, "greedy")
    halving = split_cjk(text, limit, "halving")

    for chunks in (greedy, halving):
        assert "".join(chunks) == text
        assert all(0 < len(chunk) <= limit for chunk in chunks)
    # Balancing never needs more subtitles than filling each one up.
    assert len(halving) <= len(greedy)


@pytest.mark.parametrize("text", [JA_PARAGRAPH, ZH_PARAGRAPH])
def test_split_cjk_avoids_short_chunks_after_punctuation(text):
    chunks = split_cjk(text, 20, "greedy")
    assert all(len(chunk) >= 10 for chunk in chunks[:-1])


@pytest.mark.parametrize("method", ["greedy", "halving", "punctuation"])
@pytest.mark.parametrize("content,limit,expected", [
    # Line breaks between CJK characters are dropped.
    ("今天下雨，\n明天放晴。", 6, ["今天下雨，", "明天放晴。"]),
    ("今天下雨，\r\n明天放晴。今天下雨，", 12, ["今天下雨，明天放晴。", "今天下雨，"]),
    # Spaces around Latin words are break points.
    ("我们使用 Linux 系统。", 10, {"greedy": ["我们使用 Linux", "系统。"],
                                 "punctuation": ["我们使用 Linux", "系统。"],
                                 "halving": ["我们使用", "Linux 系统。"]}),
    ("Linux\nを使います。", 8, ["Linux", "を使います。"]),
    # An ideographic space separates phrases.
    ("今日は晴れ\u3000明日は雨です", 6, ["今日は晴れ", "明日は雨です"]),
    # Rare Han characters outside the basic block.
    ("\U00020000" * 8, 4, ["\U00020000" * 4, "\U00020000" * 4]),
])
def test_split_cjk_subtitles_with_whitespace(content, limit, expected, method):
    sub = srt.Subtitle(index=1, start=datetime.timedelta(),
                       end=datetime.timedelta(seconds=4), content=content)
    if isinstance(expected, dict):
        expected = expected[method]
    assert [part.content for part in split_subtitle(sub, limit, method=method)] == expected


@pytest.mark.parametrize("text,expected", [
    ("今天下雨了", True),
    ("我们使用 Linux 系统", True),
    ("Linux を使います", True),
    ("I met 王 yesterday at the park", False),
    ("Plain English text", False),
    ("자유소프트웨어", False),
    ("1,000", False),
])
def test_is_mostly_cjk(text, expected):
    assert is_mostly_cjk(text) == expected
