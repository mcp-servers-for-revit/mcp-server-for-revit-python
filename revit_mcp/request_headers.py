# -*- coding: utf-8 -*-
"""Make HTTP request headers visible to pyRevit route handlers.

Some pyRevit releases (seen in 6.5.2) build the route ``Request`` without
copying the incoming HTTP headers, so ``request.headers`` is always empty.
The bridge authenticates with an ``Authorization`` header and rejects
browser requests by their ``Origin`` header, so without the headers every
request is refused with 401 and the Origin check cannot run.

``install`` wraps the handler's ``_prepare_request`` and copies any header
the request object is missing. On a pyRevit release that already passes
headers the wrapper adds nothing.

pyRevit runs each extension's startup script in its own Python engine, with
its own copy of the pyrevit modules, so patching ``pyrevit.routes`` from here
does not reach the server pyRevit runs. The live server is shared through
pyRevit's AppDomain env vars, so the handler class is taken from there, once
pyRevit has started it (after extension startup scripts have run).
"""

_MARKER = "_revit_mcp_copies_headers"


def _copy_headers(source, request):
    existing = set(str(key).lower() for key in request.headers.keys())
    for key in source.keys():
        if str(key).lower() not in existing:
            request.add_header(key, source.get(key))


def install(handler_cls):
    """Patch ``handler_cls._prepare_request``; return True if it was patched."""
    original = getattr(handler_cls, "_prepare_request", None)
    if original is None or getattr(original, _MARKER, False):
        return False

    def _prepare_request(self, *args, **kwargs):
        request = original(self, *args, **kwargs)
        source = getattr(self, "headers", None)
        if source is not None and request is not None:
            # A failure here leaves the headers empty, which fails closed (401).
            try:
                _copy_headers(source, request)
            except Exception:
                pass
        return request

    setattr(_prepare_request, _MARKER, True)
    handler_cls._prepare_request = _prepare_request
    return True


def live_handler_class(live_server):
    """Return the request handler class of a running pyRevit RoutesServer."""
    httpd = getattr(live_server, "server", None)
    return getattr(httpd, "RequestHandlerClass", None)


def install_on_live_server():
    """Patch the running Routes server; return False if it is not running yet."""
    from pyrevit.coreutils import envvars

    handler_cls = live_handler_class(envvars.get_pyrevit_env_var(envvars.ROUTES_SERVER))
    if handler_cls is None:
        return False
    install(handler_cls)
    return True


def install_when_server_ready(uiapp, find=install_on_live_server, max_attempts=600):
    """Patch the live server now, or on Revit idle once pyRevit has started it.

    Gives up after ``max_attempts`` idle events, e.g. when Routes is disabled.
    """
    if find():
        return True
    state = {"attempts": 0}

    def on_idling(sender, args):
        state["attempts"] += 1
        try:
            done = find()
        except Exception:
            done = True
        if done or state["attempts"] >= max_attempts:
            try:
                uiapp.Idling -= on_idling
            except Exception:
                pass

    uiapp.Idling += on_idling
    return False
