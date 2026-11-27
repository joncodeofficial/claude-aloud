"""Terminal highlighting: one line on screen, lit per word or per line."""
import re

import pytest

from claude_aloud import cli, config, terminal as t

WORDS = "uno dos tres cuatro cinco seis siete ocho".split()


def plain(s):
    return re.sub(r"\033\[[0-9;]*m", "", s)


def test_wrap_lines_fits_width():
    assert t.wrap_lines(WORDS, 14) == [(0, 3), (3, 5), (5, 7), (7, 8)]


def test_word_mode_shows_the_current_line_and_marks_the_word():
    line = t.render_line(WORDS, 4, 18, "word")
    assert plain(line) == "cuatro cinco"
    assert f"{t.HIGHLIGHT}{t.UNDERLINE}cinco" in line
    assert "cuatro" in line and f"{t.DIM}cuatro" not in line  # already spoken


def test_line_mode_lights_the_whole_line():
    assert t.render_line(WORDS, 4, 18, "line") == f"{t.HIGHLIGHT}cuatro cinco{t.RESET}"


def test_highlight_command_turns_it_on_off_and_picks_a_mode():
    assert cli.cmd_highlight(["off"]) == "highlight → off"
    assert config.reload()["highlight"] == "off"
    assert cli.cmd_highlight(["on"]) == "highlight → on (word)"
    cli.cmd_highlight(["line"])
    assert config.reload()["highlight"] == "line"
    with pytest.raises(cli.UsageError):
        cli.cmd_highlight(["karaoke"])
    assert config.reload()["highlight"] == "line"
