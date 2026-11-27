"""The reply to a /aloud or /play command must not be spoken."""

import json
import os
import tempfile
import unittest

from claude_aloud import claude


class VoiceCommandTurnTests(unittest.TestCase):
    def transcript(self, *entries):
        f = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False)
        self.addCleanup(os.unlink, f.name)
        for e in entries:
            f.write(json.dumps(e) + "\n")
        f.close()
        return {"transcript_path": f.name}

    def user(self, content, **extra):
        return {"type": "user", "message": {"role": "user", "content": content}, **extra}

    def test_reply_to_voice_command_is_skipped(self):
        data = self.transcript(
            self.user("<command-message>voice</command-message>\n"
                      "<command-name>/aloud</command-name>\n<command-args>pause</command-args>"),
            self.user([{"type": "text", "text": "## Voice control result"}], isMeta=True),
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "Paused."}]}},
        )
        self.assertTrue(claude.answered_slash_command(data))

    def test_normal_turn_with_tool_results_is_spoken(self):
        data = self.transcript(
            self.user("<command-name>/aloud</command-name>"),
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "ok"}]}},
            self.user("fix the bug"),
            self.user([{"type": "tool_result", "content": "done"}]),
        )
        self.assertFalse(claude.answered_slash_command(data))

    def test_reply_to_play_command_is_skipped(self):
        data = self.transcript(
            self.user("<command-name>/play</command-name>"),
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "Reading."}]}},
        )
        self.assertTrue(claude.answered_slash_command(data))

    def test_missing_transcript_is_spoken(self):
        self.assertFalse(claude.answered_slash_command({"transcript_path": "/nonexistent"}))


if __name__ == "__main__":
    unittest.main()
