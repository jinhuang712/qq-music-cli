"""Song fields filled after the songs are read, only when asked for: comment counts and genre names."""

from __future__ import annotations

import json
import os
from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import models
from .errors import ApiError, UsageError
from .paths import data_dir

if TYPE_CHECKING:
    from .api import Library

# Sample songs tried for a code whose detail call keeps coming back without a genre, before giving up on it.
MAX_TRIES = 3
# `--fields` help of the song-list commands, so users find the costly or stateful fields here.
SONG_FIELDS_HELP = "Applies to the songs, e.g. +genre_name for the genre as text (from genres.json in the data dir)."


def with_extras(lib: Library, songs: list[dict[str, Any]], keep: Iterable[str]) -> list[dict[str, Any]]:
    """Fill the costly song fields that `keep` asks for, so commands only pay for what they print."""
    keep = set(keep)
    if "comment_count" in keep and songs:  # one request per 10 songs
        counts = lib.comment_counts("song", [s["id"] for s in songs])
        for s in songs:
            s["comment_count"] = counts.get(str(s["id"]))
    if "genre_name" in keep:
        with_genre_names(lib, songs)
    return songs


def with_genre_names(lib: Library, songs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Name each song's `genre` code from the user's table, learning codes the table does not have yet.

    QQ Music publishes no code table: the detail call gives only the name. So every detail result teaches the
    table its code, and each unknown code costs one detail call on a sample song, once per user.
    """
    table = GenreTable()
    for s in songs:  # `song --detail` results already carry the name the API gave
        if s.get("genre_name"):
            table.learn(s.get("genre"), s.get("mid"), s["genre_name"])
    if samples := table.samples(songs):
        for code, detail in _sample_details(lib, samples):
            table.learn(code, detail.get("mid"), detail.get("genre_name"))
    for s in songs:
        if not s.get("genre_name"):
            s["genre_name"] = table.names.get(s.get("genre"))
    table.save()
    return songs


def _sample_details(lib: Library, samples: dict[int, str]) -> list[tuple[int, dict[str, Any]]]:
    codes = list(samples)
    try:
        return list(zip(codes, lib.song_details({"mid": samples[c]} for c in codes), strict=True))
    except (ApiError, UsageError):  # one bad sample must not cost the others: retry them one by one
        out = []
        for code in codes:
            try:
                out.extend((code, d) for d in lib.song_details([{"mid": samples[code]}]))
            except (ApiError, UsageError):  # this song cannot name its code: count it as a try
                out.append((code, {"mid": samples[code]}))
        return out


def genre_table_path() -> Path:
    """Where the user's genre table lives, next to the run logs and exports."""
    return data_dir() / "genres.json"


class GenreTable:
    """Genre code -> name, seeded with `models.GENRE_NAMES` and kept in `genres.json` in the data dir.

    `unnamed` lists the sample songs whose detail call had no genre, so such a code is tried at most
    `MAX_TRIES` times, each time on a different song.
    """

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or genre_table_path()
        try:
            data = json.loads(self.path.read_text())
        except (OSError, ValueError):
            data = {}
        self.names: dict[Any, str] = {**models.GENRE_NAMES, **{int(k): v for k, v in data.get("names", {}).items()}}
        self.unnamed = {int(k): list(v) for k, v in data.get("unnamed", {}).items()}
        self.changed = False

    def learn(self, code: int | None, mid: str | None, name: str | None) -> None:
        """Record what one song's detail call said about its genre code."""
        if not code or code in self.names:  # code 0 means the song has no genre
            return
        if name and ", " not in name:  # a song with two genres cannot tell which one the code is
            self.names[code] = name
            self.unnamed.pop(code, None)
        elif mid:
            self.unnamed.setdefault(code, []).append(mid)
        self.changed = True

    def samples(self, songs: Iterable[dict[str, Any]]) -> dict[int, str]:
        """One untried song for each code that has no name yet and has tries left."""
        out: dict[int, str] = {}
        for s in songs:
            code, mid = s.get("genre"), s.get("mid")
            tried = self.unnamed.get(code, []) if code else []
            if code and mid and code not in self.names and code not in out:
                if len(tried) < MAX_TRIES and mid not in tried:
                    out[code] = mid
        return out

    def save(self) -> None:
        """Write the table back if this run taught it anything."""
        if not self.changed:
            return
        data = {
            "names": {str(k): v for k, v in sorted(self.names.items())},
            "unnamed": {str(k): v for k, v in sorted(self.unnamed.items())},
        }
        tmp = self.path.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2))
            os.replace(tmp, self.path)
        except OSError:  # a table we cannot write is only a cache miss next time
            pass
