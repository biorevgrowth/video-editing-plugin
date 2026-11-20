import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import transcribe


class WordListTests(unittest.TestCase):
    def test_cli_passes_client_terms_to_whisper(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            project = Path(root)
            word_list = project / "words.txt"
            word_list.write_text("  Acme One\n\n # note\nAcme Two\n", encoding="utf-8")
            for extra, expected in (
                (["--word-list", str(word_list)], "Acme One, Acme Two."),
                ([], None),
            ):
                with self.subTest(word_list=extra):
                    model = Mock()
                    model.transcribe.return_value = {"segments": []}
                    whisper = Mock()
                    whisper.load_model.return_value = model
                    with (
                        patch.dict("sys.modules", {"whisper": whisper}),
                        patch.object(transcribe, "decode_to_pcm"),
                        patch.object(transcribe, "load_audio", return_value=([0], 1)),
                    ):
                        result = transcribe.main(["finished.mp4", str(project), *extra])
                    self.assertEqual(result, 0)
                    options = model.transcribe.call_args.kwargs
                    self.assertEqual(options["initial_prompt"], expected)
                    self.assertEqual(options["carry_initial_prompt"], bool(expected))

    def test_prompt_keeps_complete_high_priority_terms(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            word_list = Path(root) / "words.txt"
            word_list.write_text("First\n" + "x" * 697 + "\nLast\n", encoding="utf-8")
            self.assertEqual(transcribe.word_list_prompt(word_list), "First.")
