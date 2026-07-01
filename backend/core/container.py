"""
Lyra AI OS — Service Registry
Simple service registry replacing dependency-injector.
All actual service wiring happens in main.py lifespan — this module
provides a lightweight namespace for typing and documentation only.
"""
from __future__ import annotations

# Service wiring is done explicitly in main.py via app.state.
# This module exists as a reference/documentation for the DI topology.
# No external DI framework is required — FastAPI's Request.app.state
# pattern is used throughout all routers.

__all__: list[str] = []
