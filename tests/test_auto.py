"""`auto` and bare `/aloud` turn auto-read on, off, or flip it."""
import pytest

from claude_aloud import cli, config


def enabled():
    return config.reload()["enabled"]


def test_auto_without_argument_toggles():
    assert cli.cmd_auto([]) == "auto-read is now OFF"
    assert enabled() is False
    cli.cmd_auto([])
    assert enabled() is True


def test_auto_on_and_off_are_explicit():
    cli.cmd_auto(["on"])
    cli.cmd_auto(["on"])
    assert enabled() is True
    cli.cmd_auto(["off"])
    assert enabled() is False


def test_bare_aloud_toggles_and_on_off_map_to_auto():
    assert "OFF" in cli.cmd_slash([])
    assert "ON" in cli.cmd_slash(["on"])
    assert enabled() is True


def test_aloud_reuses_the_cli_commands():
    assert cli.cmd_slash(["speed", "1.5"]) == "speed → 1.5x"
    assert config.reload()["speed"] == 1.5
    with pytest.raises(cli.UsageError):
        cli.cmd_slash(["setup"])  # installing isn't available from inside Claude Code
