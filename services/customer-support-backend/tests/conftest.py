import os
import socket

os.environ["EMBEDDING_PROVIDER"] = "deterministic"
os.environ["EMBEDDING_MODEL"] = "deterministic-hash-v1"
os.environ["EMBEDDING_DIMENSION"] = "384"
os.environ["LLM_DRAFT_ENABLED"] = "false"
os.environ["LLM_PROVIDER"] = "ollama"
os.environ["ENVIRONMENT"] = "test"

import asyncio
from collections.abc import AsyncGenerator, Generator
from pathlib import Path
from uuid import uuid4

from alembic.config import Config
from alembic.script import ScriptDirectory
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import text

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.main import app
from app.models.user import UserRole
from app.schemas.user import UserCreate
from app.services.user import UserService


TENANCY_T1_REQUIRED_SCHEMA = {
    "customers": "tenant_id",
    "orders": "tenant_id",
    "tickets": "tenant_id",
    "support_queues": "tenant_id",
    "support_agent_profiles": "tenant_id",
    "knowledge_documents": "tenant_id",
}


def discover_repository_alembic_head() -> str:
    backend_root = Path(__file__).resolve().parents[1]
    config = Config(str(backend_root / "alembic.ini"))
    config.set_main_option("script_location", str(backend_root / "alembic"))
    heads = ScriptDirectory.from_config(config).get_heads()
    if len(heads) != 1:
        raise RuntimeError(
            "Repository Alembic history must have exactly one head for "
            f"integration tests; found: {', '.join(sorted(heads)) or 'none'}."
        )
    return heads[0]


async def verify_tenancy_t1_schema() -> None:
    repository_head = discover_repository_alembic_head()

    try:
        with socket.create_connection(
            (settings.postgres_host, settings.postgres_port),
            timeout=3,
        ):
            pass
    except OSError as exc:
        raise RuntimeError(
            "Test database is not reachable while verifying the T1 schema. "
            "Start the configured PostgreSQL database, then run from backend "
            "with the project virtualenv: DEBUG=false alembic upgrade head"
        ) from exc

    async with AsyncSessionLocal() as session:
        table_result = await session.execute(
            text(
                """
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = 'public'
                  AND table_name IN ('tenants', 'tenant_memberships')
                """
            )
        )
        tables = set(table_result.scalars().all())

        column_result = await session.execute(
            text(
                """
                SELECT table_name, column_name
                FROM information_schema.columns
                WHERE table_schema = 'public'
                  AND table_name = ANY(:table_names)
                """
            ),
            {
                "table_names": list(TENANCY_T1_REQUIRED_SCHEMA),
            },
        )
        columns_by_table: dict[str, set[str]] = {
            table_name: set()
            for table_name in TENANCY_T1_REQUIRED_SCHEMA
        }
        for table_name, column_name in column_result.all():
            columns_by_table.setdefault(table_name, set()).add(column_name)

        version_result = await session.execute(
            text(
                """
                SELECT version_num
                FROM alembic_version
                """
            )
        )
        versions = set(version_result.scalars().all())

    missing: list[str] = []
    for table_name in ("tenants", "tenant_memberships"):
        if table_name not in tables:
            missing.append(table_name)

    for table_name, column_name in TENANCY_T1_REQUIRED_SCHEMA.items():
        if column_name not in columns_by_table.get(table_name, set()):
            missing.append(f"{table_name}.{column_name}")

    if repository_head not in versions or missing:
        missing_text = ", ".join(sorted(missing)) or "alembic head"
        raise RuntimeError(
            "Test database schema is behind the ORM tenancy foundation. "
            f"Expected Alembic head {repository_head} and T1 schema, "
            f"but missing: {missing_text}. Run from backend with the "
            "project virtualenv: DEBUG=false alembic upgrade head"
        )


def pytest_sessionstart(session: pytest.Session) -> None:
    args = [str(arg) for arg in session.config.args]
    if args and not any(
        arg == "tests" or "tests/integration" in arg
        for arg in args
    ):
        return

    try:
        asyncio.run(asyncio.wait_for(verify_tenancy_t1_schema(), timeout=10))
    except TimeoutError:
        pytest.exit(
            "Test database did not respond while verifying the T1 schema. "
            "Start the configured PostgreSQL database, then run from backend "
            "with the project virtualenv: DEBUG=false alembic upgrade head",
            returncode=2,
        )
    except RuntimeError as exc:
        pytest.exit(str(exc), returncode=2)


class SyncASGIClient:
    class _Portal:
        def __init__(self, runner: asyncio.Runner) -> None:
            self._runner = runner

        def call(self, func, *args, **kwargs):
            result = func(*args, **kwargs)
            if asyncio.iscoroutine(result):
                return self._runner.run(result)
            return result

    def __init__(self) -> None:
        self._runner = asyncio.Runner()
        self._lifespan_cm = app.router.lifespan_context(app)
        self._runner.run(self._lifespan_cm.__aenter__())
        transport = ASGITransport(app=app)
        self._client = AsyncClient(
            transport=transport,
            base_url="http://test",
        )
        self.headers = self._client.headers
        self.portal = self._Portal(self._runner)

    def request(self, method: str, url: str, **kwargs: object) -> Response:
        return self._runner.run(self._client.request(method, url, **kwargs))

    def get(self, url: str, **kwargs: object) -> Response:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs: object) -> Response:
        return self.request("POST", url, **kwargs)

    def patch(self, url: str, **kwargs: object) -> Response:
        return self.request("PATCH", url, **kwargs)

    def put(self, url: str, **kwargs: object) -> Response:
        return self.request("PUT", url, **kwargs)

    def delete(self, url: str, **kwargs: object) -> Response:
        return self.request("DELETE", url, **kwargs)

    def close(self) -> None:
        try:
            self._runner.run(self._client.aclose())
        finally:
            try:
                app.dependency_overrides.clear()
                self._runner.run(self._lifespan_cm.__aexit__(None, None, None))
            finally:
                self._runner.close()


@pytest.fixture
def anonymous_client() -> Generator[SyncASGIClient, None, None]:
    client = SyncASGIClient()
    try:
        yield client
    finally:
        client.close()


async def create_test_user_direct(
    *,
    email: str,
    password: str,
    full_name: str,
    role: UserRole | str,
):
    async with AsyncSessionLocal() as session:
        return await UserService(session).create_user(
            UserCreate(
                email=email,
                password=password,
                full_name=full_name,
                role=UserRole(role),
            )
        )


@pytest.fixture
def client(anonymous_client: SyncASGIClient) -> Generator[SyncASGIClient, None, None]:
    password = "StrongPassword123!"
    email = f"test-admin-{uuid4()}@example.com"
    original_headers = dict(anonymous_client.headers)

    user = anonymous_client.portal.call(
        create_test_user_direct,
        email=email,
        password=password,
        full_name="Integration Test Administrator",
        role=UserRole.ADMINISTRATOR,
    )
    assert user.role == UserRole.ADMINISTRATOR

    login_response = anonymous_client.post(
        "/auth/login",
        data={
            "username": email,
            "password": password,
        },
    )

    assert login_response.status_code == 200

    token = login_response.json()["access_token"]

    anonymous_client.headers.update(
        {
            "Authorization": f"Bearer {token}",
        }
    )

    try:
        yield anonymous_client
    finally:
        anonymous_client.headers.clear()
        anonymous_client.headers.update(original_headers)


async def create_admin_headers(
    client: AsyncClient,
) -> dict[str, str]:
    password = "StrongPassword123!"
    email = f"test-admin-{uuid4()}@example.com"

    user = await create_test_user_direct(
        email=email,
        password=password,
        full_name="Integration Test Administrator",
        role=UserRole.ADMINISTRATOR,
    )
    assert user.role == UserRole.ADMINISTRATOR

    login_response = await client.post(
        "/auth/login",
        data={
            "username": email,
            "password": password,
        },
    )

    assert login_response.status_code == 200

    token = login_response.json()["access_token"]

    return {
        "Authorization": f"Bearer {token}",
    }


@pytest_asyncio.fixture
async def async_anonymous_client() -> AsyncGenerator[AsyncClient, None]:
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            try:
                yield client
            finally:
                app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def async_client(
    async_anonymous_client: AsyncClient,
) -> AsyncGenerator[AsyncClient, None]:
    headers = await create_admin_headers(async_anonymous_client)
    original_headers = dict(async_anonymous_client.headers)
    async_anonymous_client.headers.update(headers)
    try:
        yield async_anonymous_client
    finally:
        async_anonymous_client.headers.clear()
        async_anonymous_client.headers.update(original_headers)
