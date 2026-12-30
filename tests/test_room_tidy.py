"""Installing a room must not fill the disk with old backups and build folders."""
import tempfile
import unittest
from pathlib import Path

import room
import room_space


class RoomTidy(unittest.TestCase):
    def test_keeps_only_the_latest_backup_of_that_room(self):
        with tempfile.TemporaryDirectory() as folder:
            work, backups = Path(folder, "rooms"), Path(folder, "backups")
            for path in (work / "room1050/mods", work / "room1060", backups / "room1050-20261228-110619",
                         backups / "room1050-20261230-080041", backups / "room1050-20261229-150428",
                         backups / "room1060-20261228-110619", backups / "before-relight-20261230"):
                path.mkdir(parents=True)
            room.tidy("ROOM1050", work, backups)
            self.assertEqual([p.name for p in work.iterdir()], ["room1060"])
            self.assertEqual(sorted(p.name for p in backups.iterdir()),
                             ["before-relight-20261230", "room1050-20261230-080041", "room1060-20261228-110619"])

    def test_only_textures_some_room_names_stay(self):
        with tempfile.TemporaryDirectory() as folder:
            installed, backup = Path(folder, "installed"), Path(folder, "backup")
            for path in (installed / "lib", installed / "Stage1", backup / "room1050-20261230-080041"):
                path.mkdir(parents=True)
            names = [f"{n:024x}.dds" for n in range(3)]
            for name in names:
                (installed / "lib" / name).touch()
            self.assertEqual(room.prune_library(installed, backup), 0)           # no rooms found: delete nothing
            (installed / "Stage1/room1050.r1m").write_bytes(b"..lib/" + names[0].encode() + b"\0")
            (backup / "room1050-20261230-080041/room1050.r1m").write_bytes(b"lib/" + names[1].encode())
            self.assertEqual(room.prune_library(installed, backup), 1)
            self.assertEqual(sorted(p.name for p in (installed / "lib").iterdir()), names[:2])

    def test_widened_copies_go_once_installed(self):
        with tempfile.TemporaryDirectory() as folder:
            stage = Path(folder, "Stage1")
            stage.mkdir()
            for name in ("room1050.r1m", "room1050.space", "room1060.r1m"):
                (stage / name).touch()
            room_space.tidy(["room1050", "room1051"], Path(folder))
            self.assertEqual([p.name for p in stage.iterdir()], ["room1060.r1m"])

    def test_nothing_to_tidy(self):
        with tempfile.TemporaryDirectory() as folder:
            room.tidy("ROOM1050", Path(folder, "rooms"), Path(folder, "backups"))
            self.assertEqual(list(Path(folder).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
