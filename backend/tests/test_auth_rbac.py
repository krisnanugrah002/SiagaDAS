from datetime import timedelta

import pytest
from fastapi import Depends, FastAPI
from httpx import ASGITransport, AsyncClient

from app.core.deps import AuthenticatedUser, enforce_nagari_scope, require_permission, require_roles
from app.core.exceptions import SiagaDASException, register_exception_handlers
from app.core.security import create_access_token, decode_access_token
from app.main import app


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("username", "expected_role", "expected_das", "expected_nagari"),
    [
        ("pusdalops", "A1", None, None),
        ("sensor_mgr", "A2", None, None),
        ("nagari_indarung", "A3", "DAS1", "NGR-01"),
        ("relawan_indarung", "A4", "DAS1", "NGR-01"),
        ("koord_relawan", "A4_KOORD", "DAS1", "NGR-01"),
        ("pimpinan_mitra", "A6", None, None),
        ("admin_siagadas", "A7", None, None),
    ],
)
async def test_login_returns_jwt_with_required_claims(
    username: str,
    expected_role: str,
    expected_das: str | None,
    expected_nagari: str | None,
) -> None:
    """Memastikan POST /api/v1/auth/login menerbitkan JWT berisi user_id, role_code, das_id, nagari_id."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res = await client.post(
            "/api/v1/auth/login",
            json={"username": username, "password": "SiagaDAS2026!"},
        )

    assert res.status_code == 200
    body = res.json()
    assert body["token_type"] == "bearer"
    claims = decode_access_token(body["access_token"])
    assert isinstance(claims["user_id"], int)
    assert claims["role_code"] == expected_role
    assert claims["das_id"] == expected_das
    assert claims["nagari_id"] == expected_nagari
    assert body["user"]["role_code"] == expected_role


@pytest.mark.asyncio
async def test_login_rejects_invalid_credentials() -> None:
    """Memastikan kredensial salah mengembalikan 401 dengan struktur error standar."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res = await client.post(
            "/api/v1/auth/login",
            json={"username": "pusdalops", "password": "salah-password"},
        )

    assert res.status_code == 401
    assert res.json()["error"]["code"] == "UNAUTHORIZED"


@pytest.mark.asyncio
async def test_protected_endpoint_returns_401_without_or_invalid_token() -> None:
    """Memastikan endpoint terproteksi mengembalikan 401 jika token tidak ada atau tidak valid."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        no_token = await client.get("/api/v1/auth/me")
        bad_token = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer token.tidak.valid"},
        )
        expired_token_str = create_access_token(
            user_id=1,
            role_code="A1",
            expires_delta=timedelta(minutes=-5),
        )
        expired = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {expired_token_str}"},
        )

    assert no_token.status_code == 401
    assert bad_token.status_code == 401
    assert expired.status_code == 401


@pytest.mark.asyncio
async def test_auth_me_returns_profile_with_valid_token() -> None:
    """Memastikan /api/v1/auth/me mengembalikan profil pengguna aktif untuk token valid."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        login_res = await client.post(
            "/api/v1/auth/login",
            json={"username": "nagari_indarung", "password": "SiagaDAS2026!"},
        )
        token = login_res.json()["access_token"]
        me_res = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert me_res.status_code == 200
    profile = me_res.json()
    assert profile["username"] == "nagari_indarung"
    assert profile["role_code"] == "A3"
    assert profile["das_id"] == "DAS1"
    assert profile["nagari_id"] == "NGR-01"


@pytest.mark.asyncio
async def test_rbac_middleware_returns_403_for_unauthorized_roles() -> None:
    """Memastikan middleware RBAC mengembalikan 403 sesuai matriks RBAC PRD Bagian 5."""
    rbac_test_app = FastAPI()
    register_exception_handlers(rbac_test_app)

    @rbac_test_app.get("/rbac/admin-only")
    async def admin_only(
        user: AuthenticatedUser = Depends(require_roles("A7")),
    ) -> dict[str, str]:
        return {"role": user.role_code}

    @rbac_test_app.post("/rbac/alerts/confirm")
    async def confirm_alert(
        user: AuthenticatedUser = Depends(require_permission("alert", "E")),
    ) -> dict[str, str]:
        return {"confirmed_by": user.username}

    @rbac_test_app.delete("/rbac/residents")
    async def delete_resident(
        user: AuthenticatedUser = Depends(require_permission("resident", "D")),
    ) -> dict[str, str]:
        return {"deleted_by": user.username}

    @rbac_test_app.post("/rbac/drills/recap")
    async def drill_recap(
        user: AuthenticatedUser = Depends(require_permission("drill", "E")),
    ) -> dict[str, str]:
        return {"recapped_by": user.username}

    @rbac_test_app.get("/rbac/audit-logs")
    async def read_audit(
        user: AuthenticatedUser = Depends(require_permission("audit_log", "R")),
    ) -> dict[str, str]:
        return {"viewer": user.username}

    tokens: dict[str, str] = {}
    main_transport = ASGITransport(app=app)
    async with AsyncClient(transport=main_transport, base_url="http://testserver") as client:
        for uname in [
            "pusdalops",
            "sensor_mgr",
            "nagari_indarung",
            "relawan_indarung",
            "koord_relawan",
            "pimpinan_mitra",
            "admin_siagadas",
        ]:
            resp = await client.post(
                "/api/v1/auth/login",
                json={"username": uname, "password": "SiagaDAS2026!"},
            )
            tokens[uname] = resp.json()["access_token"]

    rbac_transport = ASGITransport(app=rbac_test_app)
    async with AsyncClient(transport=rbac_transport, base_url="http://testserver") as client:
        # Tanpa token -> 401
        assert (await client.get("/rbac/admin-only")).status_code == 401

        # Hanya A7 yang boleh akses admin-only dan audit-logs
        assert (
            await client.get(
                "/rbac/admin-only", headers={"Authorization": f"Bearer {tokens['admin_siagadas']}"}
            )
        ).status_code == 200
        assert (
            await client.get(
                "/rbac/admin-only", headers={"Authorization": f"Bearer {tokens['pusdalops']}"}
            )
        ).status_code == 403
        assert (
            await client.get(
                "/rbac/audit-logs", headers={"Authorization": f"Bearer {tokens['pimpinan_mitra']}"}
            )
        ).status_code == 403
        assert (
            await client.get(
                "/rbac/audit-logs", headers={"Authorization": f"Bearer {tokens['admin_siagadas']}"}
            )
        ).status_code == 200

        # Konfirmasi peringatan (alert:E) hanya untuk A1
        assert (
            await client.post(
                "/rbac/alerts/confirm", headers={"Authorization": f"Bearer {tokens['pusdalops']}"}
            )
        ).status_code == 200
        assert (
            await client.post(
                "/rbac/alerts/confirm",
                headers={"Authorization": f"Bearer {tokens['pimpinan_mitra']}"},
            )
        ).status_code == 403

        # Hapus data warga (resident:D) untuk A3 & A7; ditolak untuk A1/A4/A6
        assert (
            await client.delete(
                "/rbac/residents",
                headers={"Authorization": f"Bearer {tokens['nagari_indarung']}"},
            )
        ).status_code == 200
        assert (
            await client.delete(
                "/rbac/residents", headers={"Authorization": f"Bearer {tokens['relawan_indarung']}"}
            )
        ).status_code == 403

        # Rekap latihan (drill:E) hanya untuk A4_KOORD, bukan A4 biasa
        assert (
            await client.post(
                "/rbac/drills/recap", headers={"Authorization": f"Bearer {tokens['koord_relawan']}"}
            )
        ).status_code == 200
        assert (
            await client.post(
                "/rbac/drills/recap",
                headers={"Authorization": f"Bearer {tokens['relawan_indarung']}"},
            )
        ).status_code == 403


def test_enforce_nagari_scope_blocks_cross_nagari_for_a3() -> None:
    """Memastikan Perangkat Nagari (A3) dibatasi hanya untuk nagari miliknya."""
    a3_user = AuthenticatedUser(
        user_id=3,
        username="nagari_indarung",
        full_name="Siti Aminah",
        role_id=3,
        role_code="A3",
        role_name="Perangkat Nagari",
        das_id="DAS1",
        nagari_id="NGR-01",
        permissions=[],
    )
    enforce_nagari_scope(a3_user, "NGR-01")

    with pytest.raises(SiagaDASException) as exc_info:
        enforce_nagari_scope(a3_user, "NGR-02")
    assert exc_info.value.status_code == 403
