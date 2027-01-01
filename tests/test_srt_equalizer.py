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


def test_punctuation_counts_the_space_between_chunks():
    assert split_by_punctuation("Hi! you", 6) == ["Hi!", "you"]
    assert split_by_punctuation("Hi! you go", 7) == ["Hi!", "you go"]
    assert split_by_punctuation("Hi! yes. OK", 8) == ["Hi! yes.", "OK"]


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