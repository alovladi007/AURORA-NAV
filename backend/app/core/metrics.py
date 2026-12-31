"""Process-local Prometheus telemetry with labels limited to registered HTTP routes."""

import asyncio
import re
from time import perf_counter
from typing import Any

from fastapi import FastAPI, Response, routing
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    GCCollector,
    Histogram,
    PlatformCollector,
    ProcessCollector,
    generate_latest,
)
from starlette.routing import compile_path
from starlette.types import ASGIApp, Message, Receive, Scope, Send

METHODS = frozenset({"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"})
UNMATCHED = "unmatched"
BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 30, 60)


class _Endpoints:
    """Index the finite templates once, after all routers have been included."""

    def __init__(self, app: FastAPI, api_prefix: str) -> None:
        self.routes: dict[int, list[tuple[re.Pattern[str], str]]] = {}
        self.simulations: set[str] = set()
        prefix = api_prefix.rstrip("/") + "/simulations"
        legacy = {
            f"{prefix}/{name}"
            for name in ("ins-drift", "dvl-aiding", "lbl-positioning", "multi-auv/simulate")
        }
        # Newer FastAPI versions keep the original route in the ASGI scope
        # and supply the inclusion prefix through a separate route context.
        contexts = getattr(routing, "iter_route_contexts", iter)
        for route in contexts(app.routes):
            if not getattr(route, "methods", None) or not getattr(route, "path", None):
                continue
            regex, template, _ = compile_path(route.path)
            self.routes.setdefault(id(route.endpoint), []).append((regex, template))
            if (
                "POST" in route.methods
                and "{" not in template
                and (template.startswith(prefix + "/run/") or template in legacy)
            ):
                self.simulations.add(template)

    def label(self, scope: Scope, path: str) -> str:
        # The path only selects among precompiled templates. No path supplied
        # by a client can become a label, even on 404s or framework redirects.
        for regex, template in self.routes.get(id(scope.get("endpoint")), ()):
            if regex.fullmatch(path):
                return template
        return UNMATCHED


def _pool_metrics(registry: CollectorRegistry, pool: Any) -> None:
    """Use QueuePool's in-memory counters. Never acquire a database connection."""
    if not all(callable(getattr(pool, attr, None)) for attr in ("checkedin", "checkedout", "size")):
        return

    def connections() -> int:
        return int(pool.checkedin() + pool.checkedout())

    for name, help_text, read in (
        ("database_connections_total", "Open connections in this API process pool.", connections),
        (
            "database_connections_checked_out",
            "Pool connections in use by this process.",
            pool.checkedout,
        ),
        ("database_pool_size", "Configured pool size before overflow.", pool.size),
    ):
        Gauge(name, help_text, registry=registry).set_function(read)


class _Telemetry:
    def __init__(self, app: FastAPI, pool: Any, api_prefix: str) -> None:
        self.endpoints = _Endpoints(app, api_prefix)
        self.registry = registry = CollectorRegistry()
        # Keep the standard Python process collectors without registering globals.
        for collector in (GCCollector, PlatformCollector, ProcessCollector):
            collector(registry=registry)
        self.requests = Counter(
            "http_requests_total",
            "HTTP requests by registered route and response status.",
            ("method", "endpoint", "status"),
            registry=registry,
        )
        self.duration = Histogram(
            "http_request_duration_seconds",
            "Seconds until the last body chunk or request interruption.",
            ("method", "endpoint"),
            buckets=BUCKETS,
            registry=registry,
        )
        self.interrupted = Counter(
            "http_responses_incomplete_total",
            "Responses started without a final HTTP body chunk.",
            ("endpoint",),
            registry=registry,
        )
        self.in_progress = Gauge(
            "http_requests_in_progress", "HTTP requests currently in progress.", registry=registry
        )
        self.simulations = Gauge(
            "active_simulations",
            "In-flight synchronous simulation POST requests in this API process.",
            registry=registry,
        )
        self.ready = Gauge(
            "aurora_ready", "Last GET /ready result, 1 for ready, 0 for failure.", registry=registry
        )
        self.ready.set(float("nan"))
        self.checked_at = Gauge(
            "aurora_ready_last_check_timestamp_seconds",
            "Unix time at the last GET /ready result, zero until first probe.",
            registry=registry,
        )
        _pool_metrics(registry, pool)


class _HTTPMetrics:
    """Observe the ASGI send channel without buffering requests or streaming responses."""

    def __init__(self, app: ASGIApp, telemetry: _Telemetry) -> None:
        self.app = app
        self.metrics = telemetry

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope["path"]
        root = scope.get("root_path", "").rstrip("/")
        if root and path.startswith(root + "/"):
            path = path[len(root) :]
        if path == "/metrics":
            return await self.app(scope, receive, send)

        method = scope["method"] if scope["method"] in METHODS else "OTHER"
        metrics = self.metrics
        simulation = method == "POST" and path in metrics.endpoints.simulations
        started = perf_counter()
        metrics.in_progress.inc()
        if simulation:
            metrics.simulations.inc()
        status: str | None = None
        finished = False
        fallback = "500"

        def finish(interrupted: bool) -> None:
            nonlocal finished
            if finished:
                return
            finished = True
            elapsed = perf_counter() - started
            metrics.in_progress.dec()
            if simulation:
                metrics.simulations.dec()
            endpoint = metrics.endpoints.label(scope, path)
            code = status or fallback
            metrics.requests.labels(method, endpoint, code).inc()
            metrics.duration.labels(method, endpoint).observe(elapsed)
            if interrupted and status:
                metrics.interrupted.labels(endpoint).inc()
            if method == "GET" and endpoint == "/ready":
                metrics.ready.set(1 if code == "200" and not interrupted else 0)
                metrics.checked_at.set_to_current_time()

        async def record(message: Message) -> None:
            nonlocal status, fallback
            try:
                await send(message)
            except OSError:
                # ASGI servers can signal a closed connection on send.
                fallback = "aborted"
                raise
            if message["type"] == "http.response.start":
                code = message["status"]
                status = str(code) if isinstance(code, int) and 100 <= code <= 599 else "other"
            elif message["type"] == "http.response.pathsend" or (
                message["type"] == "http.response.body" and not message.get("more_body", False)
            ):
                finish(False)

        try:
            await self.app(scope, receive, record)
        except asyncio.CancelledError:
            fallback = "aborted"
            raise
        finally:
            # Preserve exceptions for FastAPI's outer error handler. An error
            # before headers is a 500. A stream keeps the status already sent.
            finish(True)


def install_metrics(
    app: FastAPI, *, pool: Any = None, api_prefix: str = "/api/v1"
) -> CollectorRegistry:
    """Install once per application, after route registration and before startup."""
    existing = getattr(app.state, "metrics_registry", None)
    if isinstance(existing, CollectorRegistry):
        return existing
    telemetry = _Telemetry(app, pool, api_prefix)
    app.add_middleware(_HTTPMetrics, telemetry=telemetry)
    app.state.metrics_registry = telemetry.registry

    @app.get("/metrics", tags=["Monitoring"], response_class=Response)
    async def metrics() -> Response:
        # Keep scrapes independent of Starlette's sync endpoint thread limiter.
        payload = await asyncio.to_thread(generate_latest, telemetry.registry)
        return Response(
            content=payload,
            headers={"Content-Type": CONTENT_TYPE_LATEST, "Cache-Control": "no-store"},
        )

    return telemetry.registry
