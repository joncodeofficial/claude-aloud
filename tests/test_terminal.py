"""Hooks run without a controlling terminal; find Claude Code's instead."""

import os
import unittest
from unittest import mock

import numpy as np

from claude_aloud import audio, speak, terminal as cv


class AncestorTtyTests(unittest.TestCase):
    def test_claude_pid_terminal_is_used(self):
        links = {f"/proc/4242/fd/{fd}": "/dev/pts/7" for fd in (0, 1, 2)}

        def readlink(path):
            if path in links:
                return links[path]
            raise OSError(path)

        with (
            mock.patch.dict(os.environ, {"CLAUDE_PID": "4242"}),
            mock.patch.object(cv.os, "readlink", side_effect=readlink),
        ):
            self.assertEqual(cv.ancestor_tty(), "/dev/pts/7")

    def test_pipes_and_files_are_not_terminals(self):
        with (
            mock.patch.dict(os.environ, {"CLAUDE_PID": "4242"}),
            mock.patch.object(cv.os, "readlink", return_value="pipe:[123]"),
            mock.patch.object(cv.os, "getppid", return_value=1),
        ):
            self.assertIsNone(cv.ancestor_tty())

    def test_resolve_tty_falls_back_to_ancestor(self):
        with (
            mock.patch.object(cv.os, "ttyname", side_effect=OSError),
            mock.patch.object(cv, "ancestor_tty", return_value="/dev/pts/3"),
        ):
            self.assertEqual(cv.resolve_tty(), "/dev/pts/3")


class RenderSwitchTests(unittest.TestCase):
    def test_render_false_never_touches_the_terminal(self):
        from test_playback import FakeStream, fake_sd

        FakeStream.instances = []
        piece = (np.zeros(2400, dtype=np.float32), 24000, ["Hello", "there."], [(0, .05), (.05, .1)])

        with (
            mock.patch.object(audio, "sd", fake_sd()),
            mock.patch.object(speak, "_pieces", return_value=iter([piece])),
            mock.patch.object(cv, "open_tty") as get_tty,
            mock.patch.object(cv, "on_keypress") as listener,
        ):
            stats = speak.speak("Hello there.", provider="system", render=False)
        get_tty.assert_not_called()
        listener.assert_not_called()
        self.assertTrue(stats["finished"])


if __name__ == "__main__":
    unittest.main()
