"""GoldenHour Shield: additive, fail-open security layer (see config.py for the switches).

Wiring in app/main.py is one call: install_security_layer(app, authenticate=<the app's token check>).
"""

from __future__ import annotations

import logging

log = logging.getLogger("goldenhour.security")


def build_security_app():
    from fastapi import FastAPI
    from fastapi.middleware.cors import CORSMiddleware

    from app.config import get_settings
    from app.security.router import security_router

    sub = FastAPI(title="GoldenHour Shield", docs_url=None, redoc_url=None, openapi_url=None)
    settings = get_settings()
    sub.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=settings.cors_allow_credentials,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    sub.include_router(security_router)
    return sub


def install_security_layer(app, authenticate=None) -> bool:
    """Register SecurityLayerMiddleware (which also serves /api/security/*). Returns False, and
    leaves the app untouched, when ENABLE_SECURITY_LAYER is false or anything fails."""
    try:
        from app.security.config import get_security_config
        from app.security.middleware import SecurityLayerMiddleware

        if not get_security_config().enabled:
            return False
        app.add_middleware(SecurityLayerMiddleware, security_app=build_security_app(), authenticate=authenticate)
        return True
    except Exception:
        log.exception("GoldenHour Shield not installed; core app continues without it")
        return False
