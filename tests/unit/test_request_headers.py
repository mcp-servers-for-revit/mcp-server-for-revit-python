"""The Routes header shim must expose HTTP headers to the pairing check."""
import os
from email.message import Message

import pytest
from revit_mcp import pairing, request_headers


class _Request(object):
    """Mirrors pyrevit.routes.server.base.Request."""

    def __init__(self):
        self._headers = {}

    @property
    def headers(self):
        return self._headers

    def add_header(self, key, value):
        self._headers[key] = value


def _handler_cls(passes_headers=False):
    """Mirrors pyRevit 6.5.2's HttpRequestHandler, which drops headers."""

    class Handler(object):
        def __init__(self, headers):
            self.headers = headers

        def _prepare_request(self, route, path, method, query_string=None):
            request = _Request()
            if passes_headers:
                for key in self.headers.keys():
                    request.add_header(key, self.headers.get(key))
            return request

    return Handler


def _http_headers(**values):
    message = Message()
    for key, value in values.items():
        message[key.replace("_", "-")] = value
    return message


def test_copies_dropped_headers():
    cls = _handler_cls()
    assert request_headers.install(cls) is True
    handler = cls(_http_headers(Authorization="Bearer abc", Origin="http://x"))
    request = handler._prepare_request("route", "/revit_mcp/status/", "GET")
    assert request.headers == {"Authorization": "Bearer abc", "Origin": "http://x"}


def test_install_is_idempotent_and_keeps_existing_headers():
    cls = _handler_cls(passes_headers=True)
    assert request_headers.install(cls) is True
    assert request_headers.install(cls) is False
    request = cls(_http_headers(Authorization="Bearer abc"))._prepare_request("r", "/", "GET")
    assert request.headers == {"Authorization": "Bearer abc"}


class _Event(object):
    def __init__(self):
        self.handlers = []

    def __iadd__(self, handler):
        self.handlers.append(handler)
        return self

    def __isub__(self, handler):
        self.handlers.remove(handler)
        return self

    def fire(self):
        for handler in list(self.handlers):
            handler(None, None)


class _UIApp(object):
    def __init__(self):
        self.Idling = _Event()


def test_live_handler_class_reads_running_server():
    cls = _handler_cls()

    class _HTTPServer(object):
        RequestHandlerClass = cls

    class _RoutesServer(object):
        server = _HTTPServer()

    assert request_headers.live_handler_class(_RoutesServer()) is cls
    assert request_headers.live_handler_class(None) is None


def test_waits_for_server_on_idle_then_unsubscribes():
    uiapp = _UIApp()
    ready = {"value": False}
    calls = []

    def find():
        calls.append(1)
        return ready["value"]

    assert request_headers.install_when_server_ready(uiapp, find=find) is False
    assert len(uiapp.Idling.handlers) == 1
    uiapp.Idling.fire()
    assert len(uiapp.Idling.handlers) == 1
    ready["value"] = True
    uiapp.Idling.fire()
    assert uiapp.Idling.handlers == []
    assert len(calls) == 3


def test_gives_up_after_max_attempts():
    uiapp = _UIApp()
    request_headers.install_when_server_ready(uiapp, find=lambda: False, max_attempts=2)
    uiapp.Idling.fire()
    uiapp.Idling.fire()
    assert uiapp.Idling.handlers == []


def test_paired_request_validates_only_after_install(monkeypatch, tmp_path):
    if os.name != "nt":
        pytest.skip("Windows DPAPI required")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    pairing.enable_pairing()
    sent = _http_headers(**pairing.authorization_headers())

    cls = _handler_cls()
    before = cls(sent)._prepare_request("r", "/", "GET")
    assert pairing.validate_request(before.headers) is False

    request_headers.install(cls)
    after = cls(sent)._prepare_request("r", "/", "GET")
    assert pairing.validate_request(after.headers) is True

    browser = _http_headers(Origin="http://evil.test", **pairing.authorization_headers())
    assert pairing.validate_request(cls(browser)._prepare_request("r", "/", "GET").headers) is False
