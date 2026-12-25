"""Test-only ASGI entry point that permits the runner's ephemeral Vite origin."""
import os

from fastapi.middleware.cors import CORSMiddleware

from src.main import app

test_origin = os.getenv("TWIGGY_TEST_CORS_ORIGIN")
if test_origin:
    cors = next(
        middleware for middleware in app.user_middleware
        if middleware.cls is CORSMiddleware
    )
    origins = cors.kwargs["allow_origins"]
    if test_origin not in origins:
        cors.kwargs["allow_origins"] = [*origins, test_origin]
        app.middleware_stack = None
