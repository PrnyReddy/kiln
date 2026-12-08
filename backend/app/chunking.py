"""Split resumes and job descriptions into one-idea chunks for embedding.

Recursive in spirit, with resume-specific separators: lines and bullets first,
sentences for lines that are still too long, then word boundaries. Resume
bullets are already one idea each, so semantic chunking (embedding every
sentence to find breakpoints) would cost more calls for no gain.
"""

import re

MAX_CHARS = 300
MIN_CHARS = 25  # shorter lines are headers, names or dates: no signal
MAX_RESUME_CHUNKS = 60
MAX_JD_CHUNKS = 40

_BULLET = re.compile(r"^\s*(?:[-*•▪●◦‣–]|\d+[.)])\s+")
_INLINE_BULLET = re.compile(r"\s+[•▪●◦‣]\s+")  # PDF extraction often flattens a list onto one line
_SENTENCE = re.compile(r"(?<=[.!?;])\s+")
_BOILERPLATE = re.compile(
    r"equal opportunity|benefits|salary|compensation|about us|how to apply|apply now|401\(k\)|paid time off"
    r"|\bpto\b|health insurance|dental|perks|visa sponsorship|we are an? .*employer", re.I)


def _split_long(text: str) -> list[str]:
    if len(text) <= MAX_CHARS:
        return [text]
    out, current = [], ""
    for part in _SENTENCE.split(text):
        for word in part.split():
            if current and len(current) + 1 + len(word) > MAX_CHARS:
                out.append(current)
                current = word
            else:
                current = f"{current} {word}" if current else word
        if len(current) > MAX_CHARS * 0.6:  # close a chunk at a sentence end once it is reasonably full
            out.append(current)
            current = ""
    if current:
        out.append(current)
    return out


def chunk(text: str) -> list[str]:
    """One chunk per bullet or line; wrapped continuation lines rejoin their bullet."""
    lines = _INLINE_BULLET.sub("\n", text).splitlines()
    pieces: list[str] = []
    for line in lines:
        is_bullet = bool(_BULLET.match(line))
        line = _BULLET.sub("", line).strip()
        if not line:
            continue
        # A line starting lowercase without a bullet mark is a wrapped continuation.
        if pieces and not is_bullet and line[0].islower():
            pieces[-1] += " " + line
        else:
            pieces.append(line)
    seen, out = set(), []
    for piece in pieces:
        for part in _split_long(piece):
            key = part.lower()
            if len(part) >= MIN_CHARS and key not in seen:
                seen.add(key)
                out.append(part)
    return out or [" ".join(text.split())[:MAX_CHARS]]


def resume_chunks(text: str) -> list[str]:
    return chunk(text)[:MAX_RESUME_CHUNKS]  # resumes put recent work first


def jd_chunks(text: str) -> list[str]:
    parts = chunk(text)
    kept = [p for p in parts if not _BOILERPLATE.search(p)] or parts
    return kept[:MAX_JD_CHUNKS]
