import contextlib
import io
import unittest
from unittest.mock import patch

from terradelta.cli import main
from terradelta.engine import backend


class CliTests(unittest.TestCase):
    def test_help(self):
        s = io.StringIO()
        with contextlib.redirect_stdout(s), self.assertRaises(SystemExit) as end:
            main(["--help"])
        self.assertEqual(end.exception.code, 0)
        for command in ("demo", "run", "evaluate", "benchmark"):
            self.assertIn(command, s.getvalue())

    def test_missing_config(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["run", "--config", "no-such-file.toml"]), 1)

    def test_explicit_backend_and_auto(self):
        import builtins
        original = builtins.__import__

        def without_extension(name, globals=None, locals=None, fromlist=(), level=0):
            if fromlist and "_native" in fromlist:
                raise ImportError("test: native module unavailable")
            return original(name, globals, locals, fromlist, level)
        with patch("builtins.__import__", without_extension):
            with self.assertRaisesRegex(RuntimeError, "extension unavailable"):
                backend("cpp")
            with self.assertWarnsRegex(UserWarning, "Python reference"):
                self.assertEqual(backend("auto")[0], "python")
