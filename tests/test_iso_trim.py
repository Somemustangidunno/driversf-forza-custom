"""Trimmed disc images (build/iso_trim.py) and the image writer (formats/xiso.write)."""

import contextlib
import struct
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from dsfforza.build import iso_trim
from dsfforza.formats import xiso


class Tree:
    """Files that are written as if they came from a disc."""

    def __init__(self, files):
        self.data = files
        self.entries = [xiso.FileEntry(p, k, len(d), 0x80) for k, (p, d) in enumerate(files.items())]

    def files(self):
        folders = {p.rsplit("/", n)[0] for p in self.data for n in range(1, p.count("/") + 1)}
        yield from (xiso.FileEntry(f, 0, 0, xiso.DIRECTORY) for f in folders)
        yield from self.entries

    def read(self, entry, offset=0, size=None):
        return self.data[entry.path][offset : None if size is None else offset + size]


def xex(title):
    head = bytearray(0x200)
    head[:4] = b"XEX2"
    struct.pack_into(">I", head, 0x14, 1)
    struct.pack_into(">II", head, 0x18, iso_trim.forza_roster.XEX_EXECUTION_INFO, 0x100)
    struct.pack_into(">I", head, 0x100 + 12, title)
    head[0x112] = head[0x113] = 1
    return bytes(head)


class IsoTrim(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        title = next(t for t, g in iso_trim.forza_roster.TITLES.items() if g == "FH1")
        self.files = {
            "default.xex": xex(title),
            "Media/db/gamedb.slt": b"db" * 3000,
            "Media/audio/cars/Engines/a.fsb": b"engine" * 500,
            "Media/audio/radio/song.fsb": b"song" * 200000,
            "Media/Tracks/colorado/big.bin": b"track" * 200000,
            "$SystemUpdate/su": b"x" * 5000,
            "Media/empty.txt": b"",
            **{
                f"Media/cars/CAR_{k:03}.zip": struct.pack("<I", k) * (k + 1) for k in range(300)
            },  # more than one sector of names
        }
        self.iso = self.dir / "disc.iso"
        xiso.write(Tree(self.files), Tree(self.files).entries, self.iso)

    def tearDown(self):
        self.tmp.cleanup()

    def read(self, path):
        with contextlib.closing(xiso.XIso(path)) as image:
            for name in self.files:
                with contextlib.suppress(KeyError):
                    self.assertEqual(image.find(name.upper()).path, name)
            return {e.path: image.read(e) for e in image.files() if not e.is_dir}

    def test_the_writer_keeps_every_file(self):
        self.assertEqual(self.read(self.iso), self.files)

    def test_trimmed_in_place_with_the_original_kept(self):
        whole = self.iso.read_bytes()
        kept = iso_trim.trim(self.iso, self.dir / "originals", log=lambda *_: None)
        self.assertEqual(kept.read_bytes(), whole)
        left = {p: d for p, d in self.files.items() if not any(w in p.lower() for w in ("tracks", "radio", "$system"))}
        self.assertEqual(self.read(self.iso), left)
        self.assertFalse(list(self.dir.glob("*.trimming")))
        self.assertIsNone(iso_trim.trim(self.iso, self.dir / "again", log=lambda *_: None))  # nothing more to leave out

    def test_an_image_trimmed_before_keeps_its_first_original(self):
        whole = self.iso.read_bytes()
        backup = self.dir / "originals"
        iso_trim.trim(self.iso, backup, log=lambda *_: None)
        kept = iso_trim.trim(self.iso, backup, log=lambda *_: None, drop=frozenset({"media/cars/car_007.zip"}))
        self.assertEqual(kept.read_bytes(), whole)
        self.assertEqual([p.name for p in backup.iterdir()], ["disc.iso"])
        left = self.read(self.iso)
        self.assertNotIn("Media/cars/CAR_007.zip", left)
        self.assertEqual(sum(p.startswith("Media/cars/") for p in left), 299)

    def test_only_a_car_that_is_built_from_another_disc_goes(self):
        def car(name, *games):
            made = [
                iso_trim.forza_roster.Source(g, g, f"media/cars/{name}.zip", 1, 1, "car", f"{g}.iso") for g in games
            ]
            return iso_trim.forza_roster.Car(name, made)

        cars = {
            c.name: c
            for c in (
                car("both", "FH1", "FM4"),
                car("unlisted", "FH2"),
                car("one", "FM4"),
                car("other_build", "FH2", "FM3"),
                car("pack", "FH2"),
            )
        }
        chosen = {
            ("all", "both", None): ("FH1.iso", "media/cars/both.zip"),
            ("all", "one", None): ("FM4.iso", "media/cars/one.zip"),
            ("fm3", "other_build", None): ("FM3.iso", "media/cars/other_build.zip"),  # Horizon 2's stays
            ("all", "pack", None): ("", "a.zip::media/cars/pack/"),  # built from a DLC pack: the disc's stays
        }
        with unittest.mock.patch.object(iso_trim.forza_roster, "roster", return_value=(cars, [])):
            with unittest.mock.patch.object(iso_trim, "_selection", return_value=chosen):
                self.assertEqual(iso_trim.unused_cars([]), {("FM4.iso", "media/cars/both.zip")})
            with (
                unittest.mock.patch.object(iso_trim, "_selection", side_effect=[chosen, {}]),
                self.assertRaises(ValueError),
            ):
                iso_trim.unused_cars([])

    def test_a_bad_copy_leaves_the_original_alone(self):
        whole = self.iso.read_bytes()
        with (
            unittest.mock.patch.object(iso_trim, "check", side_effect=ValueError("differs")),
            self.assertRaises(ValueError),
        ):
            iso_trim.trim(self.iso, self.dir / "originals", log=lambda *_: None)
        self.assertEqual(self.iso.read_bytes(), whole)
        self.assertEqual([p.name for p in self.dir.iterdir()], ["disc.iso"])


if __name__ == "__main__":
    unittest.main()
