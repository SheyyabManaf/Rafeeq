import logging

from azure.identity import DefaultAzureCredential
from azure.monitor.opentelemetry.exporter import AzureMonitorTraceExporter
from fastapi import FastAPI
from opentelemetry import trace
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from environment import environment

logger = logging.getLogger(__name__)


def init_tracer(app: FastAPI) -> None:
    """Initialize OpenTelemetry tracing with Azure Monitor and FastAPI instrumentation."""
    tracer_provider = TracerProvider()
    trace.set_tracer_provider(tracer_provider)

    connection_string = environment.APPLICATION_INSIGHTS_CONNECTION_STRING
    if not connection_string:
        logger.warning(
            "APPLICATION_INSIGHTS_CONNECTION_STRING is not set. Azure Monitor tracing will be disabled.")
    else:
        try:
            exporter = AzureMonitorTraceExporter(
                connection_string=connection_string, credential=DefaultAzureCredential()
            )
            tracer_provider.add_span_processor(BatchSpanProcessor(exporter))
            logger.info("Azure Monitor tracing configured successfully")
        except Exception as e:
            logger.error("Failed to initialize Azure Monitor tracing: %s", str(e))
            logger.warning("Azure Monitor tracing will be disabled.")

    # This will automatically instrument the FastAPI app
    # this should trace methods, routes
    FastAPIInstrumentor.instrument_app(app)

    logger.info("OpenTelemetry tracing with FastAPI instrumentation configured successfully")
