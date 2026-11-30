import argparse
import asyncio
import logging
import os
import signal
import sys
from uuid import UUID
from sqlalchemy.ext.asyncio import create_async_engine

from voice_service.gateway.sip import SIPServer

# Configure structured logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [%(name)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("techyhr.voice.gateway")


async def run_gateway(
    host: str,
    port: int,
    advertised_host: str | None,
    business_number: str,
    tenant_id: UUID,
    database_url: str | None,
) -> None:
    logger.info("Initializing TechyHR One SIP Voice Gateway...")
    logger.info(f"SIP Host: {host}, Port: {port}/UDP, Advertised: {advertised_host or host}, Business Number: {business_number}")
    logger.info(f"Tenant ID: {tenant_id}")
    logger.info(f"RTP Range: {os.environ.get('RTP_PORT_START', '10000')}-{os.environ.get('RTP_PORT_END', '10050')}/UDP")

    db_engine = None
    if database_url:
        try:
            db_engine = create_async_engine(database_url, pool_pre_ping=True, pool_size=5, max_overflow=10)
            logger.info("Database engine initialized for voice telemetry and knowledge grounding.")
        except Exception as e:
            logger.warning(f"Failed to initialize database engine: {e}. Running with in-memory persistence.")

    server = SIPServer(
        host=host,
        port=port,
        advertised_host=advertised_host,
        business_number=business_number,
        default_tenant_id=tenant_id,
        db_engine=db_engine,
    )

    await server.start()
    logger.info(f"TechyHR One Voice Gateway is ACTIVE and listening on {server.host}:{server.port} (UDP)")

    stop_event = asyncio.Event()

    def handle_signal(sig_name: str) -> None:
        logger.info(f"Received signal {sig_name}; initiating graceful shutdown...")
        stop_event.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, lambda s=sig.name: handle_signal(s))
        except NotImplementedError:
            # Signal handling on non-POSIX / thread
            pass

    try:
        await stop_event.wait()
    finally:
        logger.info("Stopping SIP server and terminating active dialogs...")
        server.stop()
        if db_engine:
            await db_engine.dispose()
        logger.info("Voice Gateway shutdown complete.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Start TechyHR One SIP Voice Gateway")
    parser.add_argument("--host", default=os.environ.get("SIP_HOST", "127.0.0.1"), help="SIP listen IP")
    parser.add_argument("--port", type=int, default=int(os.environ.get("SIP_PORT", "5062")), help="SIP listen UDP port")
    parser.add_argument(
        "--advertised-host",
        default=os.environ.get("SIP_ADVERTISED_HOST"),
        help="Advertised SIP/RTP IP in Contact and SDP",
    )
    parser.add_argument(
        "--business-number",
        default=os.environ.get("BRILLIANT_BUSINESS_NUMBER", "09658634099"),
        help="Brilliant PBX Business Number",
    )
    parser.add_argument(
        "--tenant-id",
        type=UUID,
        default=UUID(os.environ.get("DEFAULT_TENANT_ID", "33f45006-6d99-4934-a88c-3f8c11d8a27d")),
        help="Default tenant ID",
    )
    parser.add_argument(
        "--db-url",
        default=os.environ.get("DATABASE_URL"),
        help="PostgreSQL connection string",
    )
    args = parser.parse_args()

    asyncio.run(
        run_gateway(
            host=args.host,
            port=args.port,
            advertised_host=args.advertised_host,
            business_number=args.business_number,
            tenant_id=args.tenant_id,
            database_url=args.db_url,
        )
    )


if __name__ == "__main__":
    main()
