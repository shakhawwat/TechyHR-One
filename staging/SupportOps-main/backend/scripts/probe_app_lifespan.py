import asyncio
import os
import sys

from httpx import ASGITransport, AsyncClient

sys.path.insert(
    0,
    os.path.dirname(os.path.dirname(__file__)),
)

from app.main import app


async def main() -> int:
    print("checkpoint.imported_app", flush=True)

    try:
        async with asyncio.timeout(15):
            print("checkpoint.lifespan.begin", flush=True)
            async with app.router.lifespan_context(app):
                print("checkpoint.lifespan.entered", flush=True)
                transport = ASGITransport(app=app)
                async with AsyncClient(
                    transport=transport,
                    base_url="http://probe.local",
                ) as client:
                    print("checkpoint.request.begin", flush=True)
                    response = await client.get("/health/live")
                    print(
                        "checkpoint.request.complete",
                        response.status_code,
                        response.text,
                        flush=True,
                    )
            print("checkpoint.lifespan.exited", flush=True)
        return 0
    except TimeoutError:
        print("checkpoint.timeout", flush=True)
        return 1
    except Exception as exc:
        print(
            f"checkpoint.error {type(exc).__name__}: {exc}",
            flush=True,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
