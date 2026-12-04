import json

from qq_music_cli import extras
from qq_music_cli.errors import UsageError


class FakeLib:
    """Answers detail calls from a mid -> genre name map; a mid it does not know is an unknown song."""

    def __init__(self, names):
        self.names = names
        self.asked = []

    def song_details(self, refs):
        refs = list(refs)
        self.asked.append([r["mid"] for r in refs])
        if any(r["mid"] not in self.names for r in refs):
            raise UsageError("unknown song(s)")
        return [{"mid": r["mid"], "genre_name": self.names[r["mid"]]} for r in refs]


def song(mid, genre, name=None):
    return {"id": 1, "mid": mid, "genre": genre, "genre_name": name}


def table():
    return json.loads(extras.genre_table_path().read_text())


def test_known_codes_cost_no_request_and_write_nothing():
    lib = FakeLib({})
    songs = extras.with_genre_names(lib, [song("a", 1), song("b", 0)])
    assert [s["genre_name"] for s in songs] == ["Pop", None]  # 0 means no genre: never looked up
    assert lib.asked == [] and not extras.genre_table_path().exists()


def test_unknown_code_is_learned_once_and_kept():
    lib = FakeLib({"x": "Bossa Nova"})
    songs = extras.with_genre_names(lib, [song("x", 88), song("y", 88)])
    assert [s["genre_name"] for s in songs] == ["Bossa Nova", "Bossa Nova"]
    assert lib.asked == [["x"]]  # one sample per code
    assert table()["names"]["88"] == "Bossa Nova" and table()["names"]["1"] == "Pop"  # seed written alongside
    again = FakeLib({})
    assert extras.with_genre_names(again, [song("z", 88)])[0]["genre_name"] == "Bossa Nova"
    assert again.asked == []


def test_detail_results_teach_the_table_for_free():
    lib = FakeLib({})
    extras.with_genre_names(lib, [song("d", 91, "Gospel"), song("e", 92, "Pop, Rock")])
    assert lib.asked == []
    assert table()["names"]["91"] == "Gospel"
    assert "92" not in table()["names"] and table()["unnamed"]["92"] == ["e"]  # two genres cannot name a code


def test_code_without_a_name_is_retried_on_other_songs_then_given_up():
    lib = FakeLib({"a": None, "b": None, "c": None, "d": None})
    for mid in "abcd":
        assert extras.with_genre_names(lib, [song(mid, 70)])[0]["genre_name"] is None
    assert lib.asked == [["a"], ["b"], ["c"]]  # MAX_TRIES songs, then no more calls
    assert table()["unnamed"]["70"] == ["a", "b", "c"]
    extras.with_genre_names(lib, [song("a", 70)])
    assert len(lib.asked) == 3


def test_one_unknown_sample_does_not_cost_the_others():
    lib = FakeLib({"good": "Ska"})
    songs = extras.with_genre_names(lib, [song("good", 81), song("gone", 82)])
    assert songs[0]["genre_name"] == "Ska" and songs[1]["genre_name"] is None
    assert table()["unnamed"]["82"] == ["gone"]


def test_with_extras_only_fills_what_is_asked_for():
    lib = FakeLib({})
    assert extras.with_extras(lib, [song("a", 1)], ["name"])[0]["genre_name"] is None
    assert extras.with_extras(lib, [song("a", 1)], ["name", "genre_name"])[0]["genre_name"] == "Pop"
