import os
import tempfile
import time
import unittest
from datetime import date, timedelta
from pathlib import Path

from lora_cutoff import core

DAY = 86400


def make(root: Path, rel: str, age_days: float):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"x" * 10)
    ts = time.time() - age_days * DAY
    os.utime(p, (ts, ts))
    return p


class CoreTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.cutoff = core.cutoff_from_date(date.today() - timedelta(days=30))

    def tearDown(self):
        self._tmp.cleanup()

    def scan(self, **kw):
        kw.setdefault("basis", core.BASIS_MODIFIED)
        return core.scan(str(self.root), self.cutoff, **kw)

    def test_old_vs_new_and_non_models(self):
        make(self.root, "old.safetensors", 90)
        make(self.root, "new.safetensors", 2)
        make(self.root, "old.png", 90)          # preview image: ignored
        make(self.root, "old.json", 90)         # sidecar: ignored
        res = self.scan()
        self.assertEqual([i.rel for i in res.to_disable], ["old.safetensors"])
        self.assertEqual(res.kept_new, 1)
        self.assertEqual(res.total, 2)

    def test_subfolders_toggle(self):
        make(self.root, "a/b/deep_old.pt", 100)
        make(self.root, "top_old.ckpt", 100)
        self.assertEqual(len(self.scan(recursive=True).to_disable), 2)
        self.assertEqual(len(self.scan(recursive=False).to_disable), 1)

    def test_cutoff_day_is_inclusive_visible(self):
        make(self.root, "edge.safetensors", 30)   # exactly cutoff day, later than 00:00? older by 30*DAY
        cutoff_day_file = self.root / "today_cut.safetensors"
        cutoff_day_file.write_bytes(b"x")
        os.utime(cutoff_day_file, (self.cutoff + 60, self.cutoff + 60))
        res = self.scan()
        names = {i.rel for i in res.to_disable}
        self.assertNotIn("today_cut.safetensors", names)

    def test_exceptions(self):
        make(self.root, "Favorites/keep1.safetensors", 200)
        make(self.root, "Favorites/sub/keep2.safetensors", 200)
        make(self.root, "pony_special.safetensors", 200)
        make(self.root, "[Odd] Name.safetensors", 200)
        make(self.root, "drop.safetensors", 200)
        res = self.scan(exceptions=["favorites", "*pony*", "[Odd] Name"])
        self.assertEqual([i.rel for i in res.to_disable], ["drop.safetensors"])
        self.assertEqual(res.excepted, 4)

    def test_exception_by_relative_path_with_backslash(self):
        make(self.root, "a/b/x.safetensors", 200)
        make(self.root, "a/c/y.safetensors", 200)
        res = self.scan(exceptions=["a\\b"])
        self.assertEqual([i.rel.replace("\\", "/") for i in res.to_disable], ["a/c/y.safetensors"])

    def test_disable_and_enable_roundtrip(self):
        make(self.root, "s/old1.safetensors", 100)
        make(self.root, "old2.pt", 100)
        make(self.root, "new.safetensors", 1)
        res = self.scan()
        applied = core.disable(res.to_disable)
        self.assertEqual((applied.done, len(applied.failed)), (2, 0))
        self.assertTrue((self.root / "s/old1.safetensors.disabled").exists())
        self.assertFalse((self.root / "s/old1.safetensors").exists())
        self.assertTrue((self.root / "new.safetensors").exists())
        # second scan sees them as already disabled, nothing more to do
        again = self.scan()
        self.assertEqual(again.already_disabled, 2)
        self.assertEqual(again.to_disable, [])
        back = core.enable_all(str(self.root))
        self.assertEqual((back.done, len(back.failed)), (2, 0))
        self.assertTrue((self.root / "s/old1.safetensors").exists())
        self.assertTrue((self.root / "old2.pt").exists())

    def test_enable_never_overwrites_keeps_both(self):
        make(self.root, "dup.safetensors", 1)
        make(self.root, "dup.safetensors.disabled", 1)
        back = core.enable_all(str(self.root))
        self.assertEqual((back.done, len(back.failed), len(back.renamed)), (1, 0, 1))
        self.assertTrue((self.root / "dup.safetensors").exists())
        self.assertTrue((self.root / "dup (2).safetensors").exists())
        self.assertFalse((self.root / "dup.safetensors.disabled").exists())

    def test_disable_redownloaded_lora_keeps_both(self):
        # old copy was disabled earlier, then the same LoRA was downloaded again
        make(self.root, "F/foo.safetensors.disabled", 200)
        make(self.root, "F/foo.safetensors", 1)
        make(self.root, "F/foo (2).safetensors.disabled", 150)   # even the (2) name is taken
        items = core.collect([str(self.root / "F")], core.MODE_DISABLE)
        self.assertEqual(len(items), 1)
        res = core.disable(items)
        self.assertEqual((res.done, len(res.failed), len(res.renamed)), (1, 0, 1))
        self.assertTrue((self.root / "F/foo.safetensors.disabled").exists())
        self.assertTrue((self.root / "F/foo (2).safetensors.disabled").exists())
        self.assertTrue((self.root / "F/foo (3).safetensors.disabled").exists())
        self.assertFalse((self.root / "F/foo.safetensors").exists())

    def test_modification_time_preserved_after_rename(self):
        p = make(self.root, "keep_time.safetensors", 77)
        before = p.stat().st_mtime
        core.disable(self.scan().to_disable)
        after = (self.root / "keep_time.safetensors.disabled").stat().st_mtime
        self.assertEqual(before, after)

    def test_manual_folder_and_files_ignore_date(self):
        make(self.root, "pick/new1.safetensors", 1)        # new, still disabled: manual
        make(self.root, "pick/deep/new2.pt", 1)
        make(self.root, "pick/readme.png", 1)               # not a model
        make(self.root, "other/single.safetensors", 1)
        make(self.root, "other/untouched.safetensors", 1)
        items = core.collect(
            [str(self.root / "pick"), str(self.root / "other/single.safetensors"),
             str(self.root / "pick/new1.safetensors")],      # duplicate path, must dedupe
            core.MODE_DISABLE,
        )
        self.assertEqual(len(items), 3)
        res = core.disable(items)
        self.assertEqual((res.done, len(res.failed)), (3, 0))
        self.assertTrue((self.root / "other/untouched.safetensors").exists())
        self.assertTrue((self.root / "pick/readme.png").exists())
        # nothing left to disable in the same selection
        self.assertEqual(core.collect([str(self.root / "pick")], core.MODE_DISABLE), [])

    def test_manual_enable_only_selection(self):
        make(self.root, "a/x.safetensors.disabled", 50)
        make(self.root, "a/y.pt.disabled", 50)
        make(self.root, "b/z.safetensors.disabled", 50)
        items = core.collect([str(self.root / "a")], core.MODE_ENABLE)
        self.assertEqual(len(items), 2)
        res = core.enable(items)
        self.assertEqual((res.done, len(res.failed)), (2, 0))
        self.assertTrue((self.root / "a/x.safetensors").exists())
        self.assertTrue((self.root / "b/z.safetensors.disabled").exists())
        single = core.collect([str(self.root / "b/z.safetensors.disabled")], core.MODE_ENABLE)
        self.assertEqual(len(single), 1)

    def test_extended_length_paths_for_windows(self):
        self.assertEqual(core._fs("D:/a/b", True), "\\\\?\\D:\\a\\b")
        self.assertEqual(core._fs("\\\\?\\D:\\a", True), "\\\\?\\D:\\a")            # idempotent
        self.assertEqual(core._fs("\\\\srv\\share\\x", True), "\\\\?\\UNC\\srv\\share\\x")
        self.assertEqual(core._fs("/tmp/x", False), "/tmp/x")                      # no-op off Windows

    def test_collect_mixed_separators_and_single_file_dedupe(self):
        make(self.root, "P/deep/a.safetensors", 1)
        folder = str(self.root / "P").replace(os.sep, "/")
        items = core.collect([folder, str(self.root / "P/deep/a.safetensors")], core.MODE_DISABLE)
        self.assertEqual(len(items), 1)
        self.assertEqual(core.disable(items).done, 1)

    def test_bad_folder(self):
        with self.assertRaises(NotADirectoryError):
            core.scan(str(self.root / "nope"), self.cutoff)


if __name__ == "__main__":
    unittest.main()
