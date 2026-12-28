#!/usr/bin/env python3
"""CSV column counter for the make.fun program/v1 harness.

Reads each input file the harness drops in the input directory and, for
every line, writes how many CSV fields that line holds. A field boundary
is a comma that sits outside a double-quoted section. A double-quote
opens a quoted section that runs until the next double-quote, and two
double-quotes in a row inside a quoted section stand for one literal
double-quote character, so they do not close the section. The field
count of a line is therefore one plus its outside-quote commas, which
also makes an empty line count as one empty field.

The scan runs on raw bytes: commas, quotes and newlines are ASCII and
can never appear inside a multi-byte UTF-8 sequence, so the counts are
exact for UTF-8 input without decoding it. Quote state resets at every
line, matching the per-line definition in the brief.
"""

import os
import sys


def count_fields(line):
    """Return the field count of one CSV line given as bytes."""
    commas = 0
    in_quotes = False
    i = 0
    n = len(line)
    while i < n:
        byte = line[i]
        if byte == 0x22:  # double-quote
            if in_quotes and i + 1 < n and line[i + 1] == 0x22:
                # Doubled quote inside a quoted section: one literal
                # quote character, the section stays open.
                i += 2
                continue
            in_quotes = not in_quotes
        elif byte == 0x2C and not in_quotes:  # comma outside quotes
            commas += 1
        i += 1
    return commas + 1


def render(data):
    """Turn raw input bytes into the output bytes, one count per line."""
    if not data:
        return b""
    lines = data.split(b"\n")
    if lines[-1] == b"":
        # A trailing newline terminates the last line; it does not add
        # an extra empty line after it.
        lines.pop()
    counts = [str(count_fields(line)) for line in lines]
    return ("\n".join(counts) + "\n").encode("ascii")


def input_files():
    """Locate the harness input files, in deterministic name order."""
    for directory in (os.environ.get("MAKEFUN_INPUT_DIR"), "/input", "input"):
        if directory and os.path.isdir(directory):
            names = sorted(os.listdir(directory))
            files = [os.path.join(directory, name) for name in names
                     if os.path.isfile(os.path.join(directory, name))]
            if files:
                preferred = [path for path in files if path.endswith(".in")]
                return preferred or files
    return []


def output_dir():
    """Where result files belong: harness env first, then /output."""
    for candidate in (os.environ.get("MAKEFUN_OUTPUT_DIR"),
                      os.environ.get("ENTRY_OUT"), "/output"):
        if candidate:
            try:
                os.makedirs(candidate, exist_ok=True)
                return candidate
            except OSError:
                continue
    return os.getcwd()


def output_name(input_path):
    base = os.path.basename(input_path)
    if base.endswith(".in"):
        base = base[:-3]
    return base + ".out"


def expected_lines(data):
    """How many output lines a given input must produce."""
    if not data:
        return 0
    lines = data.count(b"\n")
    return lines if data.endswith(b"\n") else lines + 1


def write_verified(path, data):
    """Write the rendered counts, then read them back and check them.

    The read-back guards the one failure mode a correct counter can
    still hit in the harness: a truncated or stale result file. Every
    output line must be a plain decimal integer, the line count must
    match the input line count exactly, and the bytes on disk must be
    the bytes that were rendered; on any mismatch the file is written
    once more and checked again before giving up.
    """
    payload = render(data)
    for _attempt in range(2):
        with open(path, "wb") as handle:
            handle.write(payload)
        os.chmod(path, 0o644)
        with open(path, "rb") as handle:
            on_disk = handle.read()
        rows = on_disk.split(b"\n")
        if rows and rows[-1] == b"":
            rows.pop()
        well_formed = all(row.isdigit() for row in rows)
        if on_disk == payload and well_formed \
                and len(rows) == expected_lines(data):
            return
    raise OSError("output verification failed for " + path)


def main():
    files = input_files()
    if not files and len(sys.argv) > 1:
        files = [sys.argv[1]]
    target = output_dir()
    if not files:
        # No harness input found: treat stdin as the single test file.
        data = sys.stdin.buffer.read()
        write_verified(os.path.join(target, "output.out"), data)
        return 0
    for input_path in files:
        with open(input_path, "rb") as handle:
            data = handle.read()
        write_verified(os.path.join(target, output_name(input_path)), data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
