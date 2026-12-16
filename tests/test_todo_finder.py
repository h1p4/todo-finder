import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import todo_finder as tf  # noqa: E402


def write(root, rel, content, mode="w"):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, mode) as fh:
        fh.write(content)
    return path


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = tf.main(argv)
    return code, out.getvalue(), err.getvalue()


class PatternTests(unittest.TestCase):
    def setUp(self):
        self.pattern = tf.build_pattern(tf.DEFAULT_TAGS)

    def match(self, line):
        m = self.pattern.search(line)
        return m and (m.group("tag"), m.group("author"), tf.clean_text(m.group("text")))

    def test_python_comment(self):
        self.assertEqual(self.match("x = 1  # TODO: refactor"), ("TODO", None, "refactor"))

    def test_c_style_with_author(self):
        self.assertEqual(self.match("// FIXME(alice): off by one"), ("FIXME", "alice", "off by one"))

    def test_block_comment_closer_removed(self):
        self.assertEqual(self.match("/* HACK temporary */"), ("HACK", None, "temporary"))

    def test_html_comment(self):
        self.assertEqual(self.match("<!-- NOTE - check layout -->"), ("NOTE", None, "check layout"))

    def test_sql_comment(self):
        self.assertEqual(self.match("SELECT 1; -- XXX slow"), ("XXX", None, "slow"))

    def test_identifier_not_matched(self):
        self.assertIsNone(self.match("todo_list = TODO_ITEMS"))

    def test_word_boundary(self):
        self.assertIsNone(self.match("# TODOS are not tags"))

    def test_case_sensitive_by_default(self):
        self.assertIsNone(self.match("# todo lowercase"))

    def test_ignore_case(self):
        p = tf.build_pattern(["TODO"], ignore_case=True)
        self.assertIsNotNone(p.search("# todo lowercase"))

    def test_empty_tags_rejected(self):
        with self.assertRaises(ValueError):
            tf.build_pattern([])


class ScanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        write(self.root, "app.py", "def f():\n    # TODO: implement\n    pass\n")
        write(self.root, "src/main.js", "// FIXME(bob): handle null\nconst a = 1;\n")
        write(self.root, "node_modules/lib.js", "// TODO ignored dir\n")
        write(self.root, "notes.md", "nothing here\n")
        write(self.root, "image.bin", b"\x00\x01# TODO binary", mode="wb")

    def tearDown(self):
        self.tmp.cleanup()

    def test_finds_items_and_skips_excluded(self):
        items = tf.find_todos([self.root])
        found = {(i.path, i.line, i.tag) for i in items}
        self.assertEqual(found, {("app.py", 2, "TODO"), ("src/main.js", 1, "FIXME")})

    def test_author_parsed(self):
        items = tf.find_todos([self.root], tags=["FIXME"])
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].author, "bob")

    def test_exclude_glob(self):
        items = tf.find_todos([self.root], exclude_globs=["*.js"])
        self.assertEqual([i.path for i in items], ["app.py"])

    def test_include_glob(self):
        items = tf.find_todos([self.root], include_globs=["*.js"])
        self.assertEqual([i.path for i in items], ["src/main.js"])

    def test_single_file(self):
        items = tf.find_todos([os.path.join(self.root, "app.py")])
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].path, "app.py")

    def test_missing_path(self):
        with self.assertRaises(FileNotFoundError):
            tf.find_todos([os.path.join(self.root, "nope")])


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        write(self.root, "a.py", "# TODO(ana): one\n# FIXME: two\n# NOTE: three\n")

    def tearDown(self):
        self.tmp.cleanup()

    def test_text_output(self):
        code, out, _ = run_cli([self.root])
        self.assertEqual(code, 0)
        self.assertIn("a.py:1: TODO(ana): one", out)
        self.assertIn("Total: 3", out)

    def test_group_output(self):
        _, out, _ = run_cli([self.root, "--group"])
        self.assertIn("== FIXME (1) ==", out)

    def test_json_output(self):
        _, out, _ = run_cli([self.root, "-f", "json"])
        data = json.loads(out)
        self.assertEqual(len(data), 3)
        self.assertEqual(data[0]["author"], "ana")

    def test_csv_output(self):
        _, out, _ = run_cli([self.root, "-f", "csv"])
        self.assertTrue(out.startswith("path,line,tag,author,text"))

    def test_markdown_output(self):
        _, out, _ = run_cli([self.root, "-f", "markdown"])
        self.assertIn("| `a.py` | 2 | FIXME |", out)

    def test_custom_tags(self):
        _, out, _ = run_cli([self.root, "-t", "NOTE"])
        self.assertIn("Total: 1", out)

    def test_author_filter(self):
        _, out, _ = run_cli([self.root, "-a", "AN"])
        self.assertIn("Total: 1", out)

    def test_fail_on(self):
        code, _, _ = run_cli([self.root, "--fail-on", "fixme"])
        self.assertEqual(code, 1)
        code, _, _ = run_cli([self.root, "--fail-on", "BUG"])
        self.assertEqual(code, 0)

    def test_output_file(self):
        target = os.path.join(self.root, "report.json")
        code, out, _ = run_cli([os.path.join(self.root, "a.py"), "-f", "json", "-o", target])
        self.assertEqual(code, 0)
        with open(target, encoding="utf-8") as fh:
            self.assertEqual(len(json.load(fh)), 3)

    def test_missing_path_exit_code(self):
        code, _, err = run_cli([os.path.join(self.root, "missing")])
        self.assertEqual(code, 2)
        self.assertIn("error", err)

    def test_no_results(self):
        empty = os.path.join(self.root, "empty")
        os.makedirs(empty)
        _, out, _ = run_cli([empty])
        self.assertIn("No tags found.", out)


if __name__ == "__main__":
    unittest.main()
