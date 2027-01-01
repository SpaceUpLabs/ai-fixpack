"""Public CLI tests. No network, subprocesses or persistent fixtures."""

import hashlib
import importlib.util
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "plugins" / "ai-fixpack" / "scripts" / "fixpack.py"
SPEC = importlib.util.spec_from_file_location("fixpack", SCRIPT)
fixpack = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(fixpack)


class ToolkitTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.store = self.root / ".fixpack"
        self.src = self.root / "source.txt"
        self.out = self.root / "output.txt"

    def cli(self, *args, ok=True, lang="en"):
        stream = io.StringIO()
        with redirect_stdout(stream), redirect_stderr(stream):
            status = fixpack.main(["--lang", lang, "--json", "--store", str(self.store), *map(str, args)])
        data = json.loads(stream.getvalue())
        self.assertEqual(status, 0 if ok else 1, data)
        self.assertIs(data["ok"], ok)
        return data

    def test_exact_copy_preserves_bom_line_endings_and_unicode(self):
        content = b"\xef\xbb\xbfA\r\n" + "Москва. Москва!".encode() + b"\r\n"
        self.src.write_bytes(content)
        command = ("replace", self.src, self.out, "--old", "Москва", "--new", "Рига")
        self.cli(*command, ok=False)
        self.assertFalse(self.out.exists())
        self.assertEqual(self.cli(*command, "--expect", 2)["replacements"], 2)
        self.assertEqual(self.src.read_bytes(), content)
        self.assertEqual(self.out.read_bytes(), content.replace("Москва".encode(), "Рига".encode()))
        self.assertFalse(self.store.exists())

    def test_replace_rejects_empty_zero_missing_and_existing_output(self):
        self.src.write_text("A", encoding="utf-8")
        for old, expected in [("", 1), ("B", 0), ("A", -1), ("A", "two")]:
            self.cli("replace", self.src, self.out, "--old", old, "--new", "C", "--expect", expected, ok=False)
            self.assertFalse(self.out.exists())
        self.cli("replace", self.src, self.src, "--old", "A", "--new", "C", ok=False)
        self.assertEqual(self.src.read_bytes(), b"A")

    def test_locked_values_require_explicit_change(self):
        self.src.write_bytes(b"June 5: starts. June 5: ends.")
        self.cli("lock", "date", "June 5")
        self.cli("lock", "date", "June 6", ok=False)
        self.cli("change", "date", "June 6", "--was", "June 4", ok=False)
        self.cli("change", "other", "June 6", "--was", "June 5", ok=False)
        cmd = ("replace", self.src, self.out, "--old", "June 5: ends", "--new", "June 6: ends")
        self.cli(*cmd, ok=False)
        self.assertFalse(self.out.exists())
        self.cli("change", "date", "June 6", "--was", "June 5")
        self.cli(*cmd)
        self.assertEqual(self.out.read_bytes(), b"June 5: starts. June 6: ends.")
        self.assertEqual(self.cli("decisions")["decisions"], {"date": "June 6"})
        self.assertEqual(len(list((self.store / "decisions").glob("*.json"))), 2)

    def test_invalid_decision_history_fails_closed(self):
        self.cli("lock", "amount", "20")
        self.cli("lock", "date", "Friday")
        (self.store / "decisions" / "00000001.json").unlink()
        self.src.write_bytes(b"20")
        self.cli("replace", self.src, self.out, "--old", "20", "--new", "30", ok=False)
        self.assertFalse(self.out.exists())

    def test_export_is_localized_and_excludes_snapshot(self):
        self.src.write_bytes(b"private")
        self.cli("snapshot", self.src, "--note", "secret")
        self.cli("lock", "price", "100")
        self.cli("change", "price", "200", "--was", "100")
        for lang, title in [("en", "Approved decisions"), ("ru", "Согласованные решения")]:
            path = self.root / (lang + ".md")
            self.cli("export", path, "--goal", "Пример", "--status", "Draft",
                     "--evidence", "File #7", "--next", "Go", lang=lang)
            text = path.read_text(encoding="utf-8")
            for part in (title, "price = 200", "Пример", "Draft", "File #7", "Go"):
                self.assertIn(part, text)
            for part in ("private", "secret", "100"):
                self.assertNotIn(part, text)
            self.cli("export", path, ok=False)
        self.cli("export", self.store / "decisions" / "00000003.json", ok=False)
        self.assertEqual(self.cli("decisions")["decisions"], {"price": "200"})

    def test_snapshot_history_and_restore_arbitrary_bytes(self):
        self.assertEqual(self.cli("history")["snapshots"], [])
        self.assertFalse(self.store.exists())
        original = bytes(range(256)) * 5000
        self.src.write_bytes(original)
        one = self.cli("snapshot", self.src, "--note", "first")
        self.src.write_bytes(b"")
        two = self.cli("snapshot", self.src)
        self.assertNotEqual(one["id"], two["id"])
        self.assertEqual(len(self.cli("history")["snapshots"]), 2)
        self.cli("restore", one["id"], self.src, ok=False)
        self.assertEqual(self.src.read_bytes(), b"")
        self.cli("restore", one["id"], self.out)
        self.assertEqual(self.out.read_bytes(), original)
        self.assertEqual(one["sha256"], hashlib.sha256(original).hexdigest())

    def undo_versions(self, before, after, current, ok=True):
        edited, latest = self.root / "after", self.root / "current"
        for path, data in zip((self.src, edited, latest), (before, after, current)):
            path.write_bytes(data)
        self.cli("undo", self.src, edited, latest, self.out, ok=ok)
        self.assertEqual(latest.read_bytes(), current)
        if not ok:
            self.assertFalse(self.out.exists())
        else:
            return self.out.read_bytes()

    def test_undo_keeps_later_edits(self):
        actual = self.undo_versions(b"Old\r\n20\r\n", b"New\r\n20\r\n",
                                    b"Note\r\nNew\r\n25\r\n")
        self.assertEqual(actual, b"Note\r\nOld\r\n25\r\n")

    def test_undo_deleted_line_and_extra_line(self):
        actual = self.undo_versions(b"A\nB\nC\nD\nE\n", b"A\nC\nD\nExtra\nE\n",
                                    b"A\nC\nD\nExtra\nF\n")
        self.assertEqual(actual, b"A\nB\nC\nD\nF\n")

    def test_undo_conflicts_and_locks(self):
        for current in (b"Other\n", b"New\nNew\n"):
            self.undo_versions(b"Old\n", b"New\n", current, ok=False)
        self.undo_versions(b"A\nB\nC\n", b"A\nC\n", b"A\nD\nC\n", ok=False)
        self.cli("lock", "title", "New")
        self.undo_versions(b"Old\n", b"New\n", b"New\n", ok=False)

    def test_tampering_and_path_traversal(self):
        self.src.write_bytes(b"version 1")
        item = self.cli("snapshot", self.src)
        (self.store / "snapshots" / (item["id"] + ".bin")).write_bytes(b"version 2")
        for identity in (item["id"], "../secret", "a" * 32):
            self.cli("restore", identity, self.out, ok=False)
            self.assertFalse(self.out.exists())

    def test_symlinks_refused(self):
        self.src.write_bytes(b"existing")
        try:
            self.out.symlink_to(self.src)
            self.store.symlink_to(self.root, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks not available")
        self.cli("snapshot", self.src, ok=False)
        self.cli("verify", self.out, hashlib.sha256(b"existing").hexdigest(), ok=False)
        self.cli("diff", self.src, self.src, "--output", self.out, ok=False)
        self.assertEqual(self.src.read_bytes(), b"existing")

    def test_diff_and_verify(self):
        self.src.write_bytes(b"first\nold\n")
        self.out.write_bytes(b"first\nnew\n")
        report = self.root / "report.md"
        data = self.cli("diff", self.src, self.out, "--output", report, lang="ru")
        self.assertFalse(data["identical"])
        self.assertIn("-old\n+new", data["diff"])
        self.assertIn("Различаются", report.read_text(encoding="utf-8"))
        self.cli("diff", self.src, self.out, "--output", report, ok=False)
        self.cli("verify", self.src, data["before"]["sha256"].upper())
        self.cli("verify", self.out, data["before"]["sha256"], ok=False)
        self.cli("verify", self.out, "invalid", ok=False)
        self.assertTrue(self.cli("diff", self.src, self.src)["identical"])

    def test_binary_and_oversize(self):
        self.src.write_bytes(b"hello")
        for raw in (b"\x00hi", b"\xff", b"abc" * 100000):
            self.out.write_bytes(raw)
            self.assertIsNone(self.cli("diff", self.src, self.out)["diff"])
        self.out.write_bytes(b"\xff")
        self.cli("quote", self.out, "hello", ok=False)
        with self.out.open("wb") as stream:
            stream.truncate(fixpack.TEXT_LIMIT + 1)
        self.cli("quote", self.out, "hi", ok=False)

    def test_quote_is_literal(self):
        self.src.write_bytes("первая строка\r\nЦитата [1]\nЦитата [1]".encode())
        data = self.cli("quote", self.src, "Цитата [1]")
        self.assertEqual((data["matches"], data["line"]), (2, 2))
        err = self.cli("quote", self.src, "цитата", lang="ru", ok=False)
        self.assertIn("совпадения", err["error"])
        self.cli("quote", self.src, "", ok=False)


if __name__ == "__main__":
    unittest.main()
