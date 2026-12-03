# -*- coding: UTF-8 -*-
"""
Revit MCP Extension Startup
Registers all MCP routes and initializes the API
"""

from pyrevit import routes
import logging

logger = logging.getLogger(__name__)

# Some pyRevit releases drop HTTP headers before calling routes; the bridge
# needs them for pairing (Authorization) and browser rejection (Origin).
try:
    from pyrevit import HOST_APP
    from revit_mcp.request_headers import install_when_server_ready

    # At startup __revit__ may be a UIControlledApplication; both types expose Idling.
    install_when_server_ready(HOST_APP.uiapp or __revit__)  # noqa: F821
except Exception as e:
    logger.error("Could not enable request headers for MCP routes: %s", str(e))

# Initialize the main API
api = routes.API("revit_mcp")


def register_routes():
    """Register all MCP route modules"""
    try:
        # Import and register status routes
        from revit_mcp.status import register_status_routes

        register_status_routes(api)

        from revit_mcp.model_info import register_model_info_routes

        register_model_info_routes(api)

        from revit_mcp.views import register_views_routes

        register_views_routes(api)

        from revit_mcp.placement import register_placement_routes

        register_placement_routes(api)

        from revit_mcp.colors import register_color_routes

        register_color_routes(api)

        from revit_mcp.code_execution import register_code_execution_routes

        register_code_execution_routes(api)

        from revit_mcp.document import register_document_routes

        register_document_routes(api)

        logger.info("All MCP routes registered successfully")

    except Exception as e:
        logger.error("Failed to register MCP routes: %s", str(e))
        raise


# Register all routes when the extension loads
register_routes()
