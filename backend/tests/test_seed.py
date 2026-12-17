import pytest
from sqlalchemy import select

from app.core.security import verify_password
from app.db.seed import run_seed
from app.db.session import AsyncSessionLocal
from app.models import (
    AssemblyPoint,
    CriticalAsset,
    Das,
    DeviceToken,
    EmergencyContact,
    EvacuationRoute,
    MessageTemplate,
    Nagari,
    Resident,
    Role,
    Siren,
    Station,
    ThresholdVersion,
    User,
    VolunteerAssignment,
)


@pytest.mark.asyncio
async def test_seed_is_idempotent_and_meets_master_counts() -> None:
    """Memastikan skrip seed menghasilkan data lengkap dan aman dijalankan ulang (idempoten)."""
    async with AsyncSessionLocal() as session:
        first_counts = await run_seed(session)
    async with AsyncSessionLocal() as session:
        second_counts = await run_seed(session)

    assert first_counts == second_counts
    assert second_counts["t_das"] == 3
    assert second_counts["t_role"] == 7
    assert second_counts["t_nagari"] == 18
    assert second_counts["t_user"] == 7
    assert second_counts["t_station"] == 42
    assert second_counts["t_siren"] == 18
    assert second_counts["t_device_token"] == 42
    assert second_counts["t_threshold_version"] == 42
    assert second_counts["t_message_template"] == 5
    assert second_counts["t_emergency_contact"] == 6
    assert second_counts["t_resident"] >= 6
    assert second_counts["t_critical_asset"] >= 4
    assert second_counts["t_assembly_point"] >= 3
    assert second_counts["t_evacuation_route"] >= 3
    assert second_counts["t_volunteer_assignment"] >= 3


@pytest.mark.asyncio
async def test_pilot_cluster_has_residents_routes_and_volunteers() -> None:
    """Memastikan minimal 1 pilot cluster memiliki warga (3 kategori), titik kumpul, GeoJSON, dan relawan."""
    async with AsyncSessionLocal() as session:
        residents = (
            await session.execute(select(Resident).where(Resident.nagari_id == "NGR-01"))
        ).scalars().all()
        comm_categories = {r.comm_category for r in residents}
        assert {"WHATSAPP", "SMS_ONLY", "NO_PHONE"}.issubset(comm_categories)

        points = (
            await session.execute(select(AssemblyPoint).where(AssemblyPoint.nagari_id == "NGR-01"))
        ).scalars().all()
        assert len(points) >= 1

        routes = (
            await session.execute(select(EvacuationRoute).where(EvacuationRoute.nagari_id == "NGR-01"))
        ).scalars().all()
        assert len(routes) >= 1
        assert all(r.geojson_geom.get("type") == "LineString" for r in routes)

        assignments = (
            await session.execute(
                select(VolunteerAssignment).where(VolunteerAssignment.nagari_id == "NGR-01")
            )
        ).scalars().all()
        assert len(assignments) >= 1

        admin = (
            await session.execute(select(User).where(User.username == "admin_siagadas"))
        ).scalar_one()
        assert verify_password("SiagaDAS2026!", admin.password_hash)

        # Pastikan seluruh tabel inti terisi sesuai relasi
        assert len((await session.execute(select(Das))).scalars().all()) == 3
        assert len((await session.execute(select(Role))).scalars().all()) == 7
        assert len((await session.execute(select(Nagari))).scalars().all()) == 18
        assert len((await session.execute(select(Station))).scalars().all()) == 42
        assert len((await session.execute(select(Siren))).scalars().all()) == 18
        assert len((await session.execute(select(DeviceToken))).scalars().all()) == 42
        assert len((await session.execute(select(ThresholdVersion))).scalars().all()) == 42
        assert len((await session.execute(select(MessageTemplate))).scalars().all()) == 5
        assert len((await session.execute(select(EmergencyContact))).scalars().all()) == 6
        assert len((await session.execute(select(CriticalAsset))).scalars().all()) >= 4
