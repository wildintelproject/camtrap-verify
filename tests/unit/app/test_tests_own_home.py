"""The suite keeps to itself: nothing it makes may land in the folders of who runs it."""
import tempfile
from pathlib import Path

from camtrap_verify.shared.infrastructure.settings import settings


def test_the_home_and_the_sessions_of_the_tests_are_temporary():
    temporary = Path(tempfile.gettempdir()).resolve()
    assert Path.home().resolve().is_relative_to(temporary)
    assert settings.default_output_dir.resolve().is_relative_to(temporary)
