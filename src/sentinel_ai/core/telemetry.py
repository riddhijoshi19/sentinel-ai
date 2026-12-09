import logging

from dataclasses import dataclass
from urllib.parse import urlparse

from fastapi import FastAPI

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource

from opentelemetry.sdk.trace import (
    TracerProvider,
)

from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
)

from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
    OTLPSpanExporter,
)

from opentelemetry.sdk._logs import (
    LoggerProvider,
    LoggingHandler,
)

from opentelemetry.sdk._logs.export import (
    BatchLogRecordProcessor,
)

from opentelemetry.exporter.otlp.proto.http._log_exporter import (
    OTLPLogExporter,
)

from opentelemetry.instrumentation.fastapi import (
    FastAPIInstrumentor,
)

from opentelemetry.instrumentation.httpx import (
    HTTPXClientInstrumentor,
)


@dataclass
class TelemetryRuntime:
    tracer_provider: TracerProvider
    logger_provider: LoggerProvider
    log_handler: LoggingHandler
    logger: logging.Logger

    def shutdown(self) -> None:
        self.logger.removeHandler(
            self.log_handler
        )

        self.logger_provider.shutdown()
        self.tracer_provider.shutdown()


def configure_telemetry(
    app: FastAPI,
    service_name: str,
    otlp_endpoint: str,
    logger_name: str,
    environment: str = "local-lab",
) -> TelemetryRuntime:

    parsed = urlparse(otlp_endpoint)

    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
    ):
        raise ValueError("Invalid OTLP endpoint")

    endpoint = otlp_endpoint.rstrip("/")

    resource = Resource.create(
        {
            "service.name": service_name,
            "deployment.environment.name": environment,
        }
    )

    tracer_provider = TracerProvider(
        resource=resource
    )

    span_exporter = OTLPSpanExporter(
        endpoint=f"{endpoint}/v1/traces",
        timeout=5,
    )

    tracer_provider.add_span_processor(
        BatchSpanProcessor(
            span_exporter,
            max_queue_size=2048,
            max_export_batch_size=512,
        )
    )

    trace.set_tracer_provider(
        tracer_provider
    )

    logger_provider = LoggerProvider(
        resource=resource
    )

    log_exporter = OTLPLogExporter(
        endpoint=f"{endpoint}/v1/logs",
        timeout=5,
    )

    logger_provider.add_log_record_processor(
        BatchLogRecordProcessor(
            log_exporter,
            max_queue_size=2048,
            max_export_batch_size=512,
        )
    )

    handler = LoggingHandler(
        level=logging.INFO,
        logger_provider=logger_provider,
    )

    logger = logging.getLogger(logger_name)
    logger.setLevel(logging.INFO)
    logger.addHandler(handler)

    FastAPIInstrumentor.instrument_app(
        app,
        tracer_provider=tracer_provider,
        excluded_urls="health,metrics",
    )

    HTTPXClientInstrumentor().instrument(
        tracer_provider=tracer_provider
    )

    return TelemetryRuntime(
        tracer_provider=tracer_provider,
        logger_provider=logger_provider,
        log_handler=handler,
        logger=logger,
    )