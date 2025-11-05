"""Unit tests for TextToMP3Converter and related components."""

import os
import tempfile
import threading
import time
from unittest import TestCase, main
from unittest.mock import patch, MagicMock

from txt_to_mp3 import (
    TextToMP3Converter,
    TempFileManager,
    ProgressMonitor,
)


class TestTextToMP3Converter(TestCase):
    """Test cases for the TextToMP3Converter class."""

    def setUp(self):
        """Set up test fixtures."""
        self.test_file = tempfile.NamedTemporaryFile(delete=False, suffix=".txt")
        self.test_file.write(b"Test content")
        self.test_file.close()
        self.output_dir = tempfile.mkdtemp()

    def tearDown(self):
        """Clean up test fixtures."""
        os.unlink(self.test_file.name)
        os.rmdir(self.output_dir)

    @patch("subprocess.run")
    def test_converter_initialization(self, mock_run):
        """Test converter initialization with valid parameters."""
        mock_run.return_value = MagicMock(stdout="Zosia (Enhanced) pl_PL\n", returncode=0)

        converter = TextToMP3Converter(
            input_file=self.test_file.name, voice="Zosia (Enhanced)", output_dir=self.output_dir
        )

        self.assertEqual(converter.input_file, os.path.abspath(self.test_file.name))
        self.assertEqual(converter.voice, "Zosia (Enhanced)")
        self.assertEqual(converter.output_dir, os.path.abspath(self.output_dir))

    def test_invalid_input_file(self):
        """Test initialization with non-existent input file."""
        with self.assertRaises(ValueError):
            TextToMP3Converter(input_file="nonexistent.txt", voice="Zosia (Enhanced)", output_dir=self.output_dir)

    @patch("subprocess.run")
    def test_invalid_voice(self, mock_run):
        """Test initialization with invalid voice."""
        mock_run.return_value = MagicMock(stdout="Samantha en_US\n", returncode=0)

        with self.assertRaises(ValueError):
            TextToMP3Converter(input_file=self.test_file.name, voice="NonexistentVoice", output_dir=self.output_dir)


class TestTempFileManager(TestCase):
    """Test cases for the TempFileManager class."""

    def test_temp_file_creation(self):
        """Test temporary file creation and cleanup."""
        with TempFileManager() as manager:
            temp_file = manager.create_temp_file(suffix=".txt")
            self.assertTrue(os.path.exists(temp_file))
            temp_dir = os.path.dirname(temp_file)

        # After context exit, files should be cleaned up
        self.assertFalse(os.path.exists(temp_file))
        self.assertFalse(os.path.exists(temp_dir))

    def test_multiple_files(self):
        """Test managing multiple temporary files."""
        with TempFileManager() as manager:
            files = [manager.create_temp_file() for _ in range(3)]
            for f in files:
                self.assertTrue(os.path.exists(f))

        # All files should be cleaned up
        for f in files:
            self.assertFalse(os.path.exists(f))


class TestProgressMonitor(TestCase):
    """Test cases for the ProgressMonitor class."""

    def test_monitor_lifecycle(self):
        """Test progress monitor start and stop."""
        with ProgressMonitor("Test Operation") as stop_event:
            self.assertIsInstance(stop_event, threading.Event)
            self.assertFalse(stop_event.is_set())
            time.sleep(0.1)  # Let the monitor run briefly

        # Monitor should be stopped after context exit
        self.assertTrue(stop_event.is_set())

    def test_monitor_early_stop(self):
        """Test early stopping of progress monitor."""
        with ProgressMonitor("Test Operation") as stop_event:
            stop_event.set()  # Stop early
            time.sleep(0.1)  # Give thread time to stop

        self.assertTrue(stop_event.is_set())


if __name__ == "__main__":
    main()
