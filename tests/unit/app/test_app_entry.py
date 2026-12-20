"""#213: the port of the packaged app is one nobody listens on — on Windows too, where ``SO_REUSEADDR`` would bind a taken one."""
import socket
from types import SimpleNamespace

import pytest

from camtrap_verify.web import app_entry


@pytest.mark.parametrize("platform, options", [("win32", ["exclusive"]), ("linux", [])])
def test_the_port_is_asked_for_exclusively_on_windows(monkeypatch, platform, options):
    asked = []

    class Socket:
        def __init__(self, *_args):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def setsockopt(self, _level, option, _value):
            asked.append(option)

        def bind(self, _address):
            pass

    fake = SimpleNamespace(socket=Socket, AF_INET=socket.AF_INET, SOCK_STREAM=socket.SOCK_STREAM, SOL_SOCKET=socket.SOL_SOCKET,
                           SO_EXCLUSIVEADDRUSE="exclusive", SO_REUSEADDR="reuse")
    monkeypatch.setattr(app_entry, "socket", fake)
    monkeypatch.setattr(app_entry, "sys", SimpleNamespace(platform=platform))

    assert app_entry._find_free_port(9000, 9001) == 9000
    assert asked == options
