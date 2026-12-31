import re
import os
import unicodedata
from datetime import timedelta
from typing import List

import srt



def validate_file_path(file_path: str, must_exist: bool = False) -> str:
    """Validate and normalize file paths to prevent directory traversal."""
    if not file_path:
        raise ValueError("File path cannot be empty")
    
    # Normalize path and convert to absolute
    abs_path = os.path.abspath(os.path.normpath(file_path))
    
    # Security check for path traversal attempts
    if os.path.relpath(abs_path).startswith('..'):
        raise ValueError(f"Invalid path traversal attempt: {file_path}")
    
    if must_exist and not os.path.isfile(abs_path):
        raise FileNotFoundError(f"File does not exist: {abs_path}")
        
    return abs_path


def load_srt(filepath: str) -> List[srt.Subtitle]:
    """Load SRT file with path validation"""
    clean_path = validate_file_path(filepath, must_exist=True)
    with open(clean_path, 'r') as f:
        return list(srt.parse(f.read()))


def write_srt(filepath: str, subs: List[srt.Subtitle]):
    """Write SRT file with path validation"""
    clean_path = validate_file_path(filepath)
    os.makedirs(os.path.dirname(clean_path), exist_ok=True)
    with open(clean_path, "w") as f:
        f.write(srt.compose(subs))


def whisper_result_to_srt(segments: List[dict]) -> List[srt.Subtitle]:
    """Convert Whisper ASR result segments to a list of srt.Subtitle items."""
    subs = []

    for i, segment in enumerate(segments, start=1):
        start_time = timedelta(seconds=float(segment['start']))
        end_time = timedelta(seconds=float(segment['end']))        
        content = segment['text']
        subs.append(srt.Subtitle(index=i, content=content,
                    start=start_time, end=end_time))

    return subs


def split_subtitle(sub: srt.Subtitle, target_chars: int = 42, start_from_index: int = 1, method: str = 'greedy') -> List[srt.Subtitle]:
    """If the subtitle length is > target_chars, split it into a list of subtitles within the same
    time span. If not, return the subtitle as is. The time code is adjusted proportionally
    to the length of the subtitle.

    Subtitles written mostly in Chinese or Japanese do not depend on spaces. They
    split at punctuation, spaces or character boundaries; see split_cjk.

    Args:
        sub: A srt.Subtitle object.
        target_chars: The max number of characters for a subtitle line.
        start_from_index: The start index of the subtitle item.
        method: algorithm for splitting - either "greedy" (default), "halving" or "punctuation".

    Returns:
        An array of one or more subtitle items.
    """

    assert method in {'greedy', 'halving', 'punctuation'}, method

    if len(sub.content) <= target_chars:
        # keep this item as is, only adjust the start index if necessary.
        sub.index = start_from_index + 1
        return [sub]

    elif target_chars > 0 and is_mostly_cjk(sub.content):
        text_chunks = split_cjk(sub.content, target_chars, method)
    elif method == "greedy":
        text_chunks = split_greedy(sub.content, target_chars)
    elif method == "halving":
        text_chunks = split_at_half(sub.content, target_chars)
    else:
        text_chunks = split_by_punctuation(sub.content, target_chars)

    # Create a new subtitle item for each text chunk, proportional to its length.
    split_subs = []
    total_length = len(sub.content)
    current_time = sub.start

    for i, chunk in enumerate(text_chunks):
        chunk_length = len(chunk)
        chunk_duration = chunk_length / total_length * (sub.end - sub.start)
        start_time = current_time

        # set end time to original sub item end time if this is the last chunk.
        if i == len(text_chunks) - 1:
            end_time = sub.end
        else:
            end_time = current_time + chunk_duration

        new_subtitle = srt.Subtitle(
            index=start_from_index + i,
            start=start_time,
            end=end_time,
            content=chunk
        )
        split_subs.append(new_subtitle)
        current_time = end_time

    return split_subs


def equalize_srt_file(srt_path: str, output_srt_path: str, target_chars: int, method='greedy'):
    """Load subs from an SRT file and output equalized subtitles to a new SRT file.
    """
    assert method in {'greedy', 'halving', 'punctuation'}, method
    subs = load_srt(srt_path)

    adjusted_subs = []
    last_index = 0

    # Limit each subtitle to a maximum character length, splitting into
    # multiple subtitle items if necessary.
    for sub in subs:
        new_subs = split_subtitle(
            sub=sub, target_chars=target_chars, start_from_index=last_index, method=method)
        last_index = new_subs[-1].index
        adjusted_subs.extend(new_subs)

    # Write the result to a new file
    write_srt(filepath=output_srt_path, subs=adjusted_subs)


# Kana and Han ideographs, used to recognise Chinese and Japanese text.
CJK_CHARS = ('々ぁ-ゖゝ-ゟァ-ヺー-ヿ'
             '㐀-䶿一-鿿豈-﫿\U00020000-\U0003FFFF')
# Characters that end a phrase. A break right after them is preferred.
CJK_CLOSING = '、。，！？；：…—」』”’）】》〉.,!?)]'
# Characters that must not start a chunk: closing marks, small kana, prolonged sound
# and iteration marks.
CJK_NO_CHUNK_START = CJK_CLOSING + 'ーぁぃぅぇぉっゃゅょゎゕゖァィゥェォッャュョヮヵヶ々ゝゞヽヾ'
# Characters that must not end a chunk: opening brackets and quotes.
CJK_NO_CHUNK_END = '「『“‘（【《〈(['

_CJK_SPACES = ' 　'
# Characters next to which a line break carries no meaning and can be removed.
_CJK_CONTEXT = f'[{CJK_CHARS}　-〿＀-￯…—“”‘’]'
_NON_CJK_WORD = re.compile(f'[^\\W\\d_{CJK_CHARS}]+')
_CJK_CHAR = re.compile(f'[{CJK_CHARS}]')
# Runs of katakana are usually a single loanword, so do not break inside them.
_KATAKANA_PAIR = re.compile('[\u30A1-\u30FA\u30FC]{2}')


def is_mostly_cjk(text: str) -> bool:
    """Return True if Chinese or Japanese characters outnumber words in other scripts."""
    cjk_chars = len(_CJK_CHAR.findall(text))
    return cjk_chars > 0 and cjk_chars >= len(_NON_CJK_WORD.findall(text))


def split_cjk(sentence: str, target_chars: int, method: str = 'greedy') -> List[str]:
    """Split Chinese or Japanese text into chunks of at most target_chars characters.

    Line breaks between CJK characters are removed and other whitespace is collapsed
    to a single space (an ideographic space is kept as is). Chunks may break at spaces,
    which are dropped, or between characters, but not before closing punctuation or
    small kana, after opening brackets, inside ASCII words, numbers or katakana
    words, or before combining marks. If no such break fits, the character limit wins.

    The "greedy" and "punctuation" methods fill each chunk, preferring the last break
    after punctuation or at a space if it falls in the second half of the chunk.
    "halving" uses as few chunks as possible and balances their lengths, preferring
    breaks after punctuation or at spaces.
    """
    text = _normalize_cjk_whitespace(sentence)
    if method == 'halving':
        return _balance_cjk(text, target_chars)
    return _fill_cjk(text, target_chars)


def _normalize_cjk_whitespace(text: str) -> str:
    text = re.sub(f'(?<={_CJK_CONTEXT})[^\\S　]*\n[^\\S　]*(?={_CJK_CONTEXT})', '', text)
    text = re.sub(r'\s+', lambda m: '　' if set(m.group()) == {'　'} else ' ', text)
    return text.strip()


def _cjk_breaks(text: str) -> List[tuple]:
    """Return possible breaks as (chunk end, next chunk start, preferred) tuples."""
    breaks = []
    for i in range(1, len(text)):
        prev, char = text[i - 1], text[i]
        if char in _CJK_SPACES:
            breaks.append((i, i + 1, True))
        elif (prev not in _CJK_SPACES
              and char not in CJK_NO_CHUNK_START
              and prev not in CJK_NO_CHUNK_END
              and not (prev + char).isascii()
              and not _KATAKANA_PAIR.fullmatch(prev + char)
              and not unicodedata.category(char).startswith('M')):
            breaks.append((i, i, prev in CJK_CLOSING))
    return breaks


def _fill_cjk(text: str, target_chars: int) -> List[str]:
    breaks = _cjk_breaks(text)
    chunks = []
    start = 0
    while len(text) - start > target_chars:
        limit = start + target_chars
        candidates = [b for b in breaks if start < b[0] <= limit]
        # Only prefer punctuation late in the chunk to avoid very short chunks.
        preferred = [b for b in candidates if b[2] and b[0] - start >= target_chars / 2]
        if preferred:
            end, next_start, _ = preferred[-1]
        elif candidates:
            end, next_start, _ = candidates[-1]
        else:
            end = next_start = limit
        chunks.append(text[start:end])
        start = next_start
    chunks.append(text[start:])
    return chunks


def _balance_cjk(text: str, target_chars: int) -> List[str]:
    """Use as few chunks as possible, of similar length, preferring preferred breaks."""
    breaks = _cjk_breaks(text)
    ideal = len(text) / -(-len(text) // target_chars)
    plain_break_cost = target_chars ** 2 / 4
    # For each chunk start, the best (chunk count, cost, first break) covering the rest.
    best = {}
    for start in sorted({0} | {b[1] for b in breaks}, reverse=True):
        options = []
        if len(text) - start <= target_chars:
            options.append((1, (len(text) - start - ideal) ** 2, None))
        for brk in breaks:
            end, next_start, preferred = brk
            if start < end <= start + target_chars and next_start in best:
                count, cost, _ = best[next_start]
                cost += (end - start - ideal) ** 2 + (0 if preferred else plain_break_cost)
                options.append((count + 1, cost, brk))
        if options:
            # On a tie, keep the longer chunk first.
            best[start] = min(options, key=lambda o: (o[0], o[1], -o[2][0] if o[2] else 0))

    if 0 not in best:  # Some stretch has no allowed break within the limit.
        return _fill_cjk(text, target_chars)

    chunks = []
    start = 0
    while best[start][2] is not None:
        end, next_start, _ = best[start][2]
        chunks.append(text[start:end])
        start = next_start
    chunks.append(text[start:])
    return chunks


def split_greedy(sentence: str, target_chars: int) -> List[srt.Subtitle]:
    """Split subtitles into chunks of target_chars length as soon as possible.
    """

    text_chunks = []
    current_chunk = ''
    words = sentence.split()
    for word in words:
        if current_chunk and len(current_chunk) + len(word) + 1 > target_chars:
            text_chunks.append(current_chunk.strip())
            current_chunk = word + ' '
        else:
            current_chunk += word + ' '
    if current_chunk:
        text_chunks.append(current_chunk.strip())

    return text_chunks


def split_at_half(sentence, target_chars):
    """Try to split subtitles into similar line lengths takign commas into account."""

    if len(sentence) <= target_chars or ' ' not in sentence:
        return [sentence]

    # find the central space
    center = len(sentence) // 2
    space_indices = []
    for ix, char in enumerate(sentence):
        if char == ' ':
            distance_to_center = abs(ix-center)
            if distance_to_center < target_chars / 4 and ix > 0 and sentence[ix-1] == ',':
                # boost splitting on commas that are not exacly in the middle, but close to
                distance_to_center /= 10

            space_indices.append((ix, distance_to_center))

    closest_space_to_center = sorted(space_indices, key=lambda x: x[1])[0][0]

    # recursively call this function until the length is bellow limit
    left = sentence[:closest_space_to_center]
    right = sentence[closest_space_to_center+1:]
    return split_at_half(left, target_chars) + split_at_half(right, target_chars)


def split_by_punctuation(sentence: str, target_chars: int) -> List[str]:
    """Split subtitles into chunks of target_chars length by punctuation."""

    if len(sentence) <= target_chars:
        return [sentence]

    # use regex to split the sentence by punctuation
    # Quote characters: ASCII '\" curly ""'' low-9 „‚ guillemets «»‹›
    chunks = re.split(r'([.,!?]+[\'""\u201C\u201D\u2018\u2019\u201E\u201A\u00AB\u00BB\u2039\u203A]*)', sentence)
    normalized_chunks = []
    for chunk in chunks:
        # strip whitespace
        chunk = chunk.strip()

        # if this chunk is an empty one, skip it
        if not chunk:
            continue

        if len(chunk) > target_chars:
            normalized_chunks.extend(split_greedy(chunk, target_chars))
            continue

        if normalized_chunks:
            if re.fullmatch(r'[.,!?]+[\'""\u201C\u201D\u2018\u2019\u201E\u201A\u00AB\u00BB\u2039\u203A]*', chunk):
                # add punctuation to the last chunk
                chunk = normalized_chunks.pop() + chunk
            elif len(chunk) + len(normalized_chunks[-1]) <= target_chars:
                # add this chunk to the last one since they still under the limit allowed
                chunk = normalized_chunks.pop() + ' ' + chunk

        normalized_chunks.append(chunk)

    return normalized_chunks