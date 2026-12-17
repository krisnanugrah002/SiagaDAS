"""Skrip seed data idempoten untuk SiagaDAS (BE-02)."""

import asyncio
import os
from collections import defaultdict
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password, hash_token
from app.db.seed_data import (
    DAS_DATA,
    EMERGENCY_CONTACTS,
    MESSAGE_TEMPLATES,
    NAGARI_DATA,
    PILOT_ASSEMBLY_POINTS,
    PILOT_CRITICAL_ASSETS,
    PILOT_EVACUATION_ROUTES,
    PILOT_RESIDENTS,
    ROLE_DATA,
    STATION_DATA,
    USER_ACCOUNTS,
    ZONE_THRESHOLDS,
)
from app.db.session import AsyncSessionLocal, engine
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


def _compute_nagari_centers() -> dict[str, tuple[Decimal, Decimal]]:
    """Menghitung koordinat pusat (rata-rata lat/lng stasiun) untuk tiap nagari."""
    grouped: dict[str, list[tuple[Decimal, Decimal]]] = defaultdict(list)
    for st in STATION_DATA:
        grouped[st["nagari_id"]].append((Decimal(st["latitude"]), Decimal(st["longitude"])))

    centers: dict[str, tuple[Decimal, Decimal]] = {}
    for nagari_id, coords in grouped.items():
        avg_lat = (sum(c[0] for c in coords) / Decimal(len(coords))).quantize(Decimal("0.000001"))
        avg_lng = (sum(c[1] for c in coords) / Decimal(len(coords))).quantize(Decimal("0.000001"))
        centers[nagari_id] = (avg_lat, avg_lng)
    return centers


async def _upsert_ignore(
    session: AsyncSession,
    model: type[Any],
    rows: list[dict[str, Any]],
    conflict_cols: list[str],
) -> None:
    """Melakukan bulk insert dengan ON CONFLICT DO NOTHING agar idempoten."""
    if not rows:
        return
    stmt = pg_insert(model).values(rows).on_conflict_do_nothing(index_elements=conflict_cols)
    await session.execute(stmt)


async def run_seed(session: AsyncSession) -> dict[str, int]:
    """Menjalankan seluruh tahapan seeding secara idempoten dan mengembalikan ringkasan baris."""
    default_password = os.getenv("SEED_DEFAULT_PASSWORD", "SiagaDAS2026!")
    dev_token_prefix = os.getenv("SEED_TOKEN_PREFIX", "siagadas-dev")

    # 1. Master DAS & Role
    await _upsert_ignore(session, Das, DAS_DATA, ["das_id"])
    await _upsert_ignore(session, Role, ROLE_DATA, ["role_id"])

    # 2. Master Nagari (18 nagari)
    centers = _compute_nagari_centers()
    nagari_rows = [
        {
            "nagari_id": n["nagari_id"],
            "das_id": n["das_id"],
            "nagari_name": n["nagari_name"],
            "slug": n["slug"],
            "district_name": n["district_name"],
            "pilot_cluster": n["pilot_cluster"],
            "center_lat": centers[n["nagari_id"]][0],
            "center_lng": centers[n["nagari_id"]][1],
        }
        for n in NAGARI_DATA
    ]
    await _upsert_ignore(session, Nagari, nagari_rows, ["nagari_id"])

    # 3. Akun Pengguna A1-A7
    role_rows = (await session.execute(select(Role))).scalars().all()
    role_map = {r.role_code: r.role_id for r in role_rows}
    password_hash = hash_password(default_password)

    user_rows = [
        {
            "role_id": role_map[u["role_code"]],
            "das_id": u["das_id"],
            "nagari_id": u["nagari_id"],
            "username": u["username"],
            "full_name": u["full_name"],
            "email": u["email"],
            "phone_number": u["phone_number"],
            "password_hash": password_hash,
            "agency_name": u["agency_name"],
            "is_active": True,
        }
        for u in USER_ACCOUNTS
    ]
    await _upsert_ignore(session, User, user_rows, ["username"])

    users = (await session.execute(select(User))).scalars().all()
    user_by_username = {u.username: u for u in users}
    admin_user = user_by_username["admin_siagadas"]
    pusdalops_user = user_by_username["pusdalops"]
    nagari_user = user_by_username["nagari_indarung"]
    relawan_user = user_by_username["relawan_indarung"]

    # 4. 42 Stasiun Pantau
    station_rows = [
        {
            "station_code": s["station_code"],
            "das_id": s["das_id"],
            "nagari_id": s["nagari_id"],
            "station_name": s["station_name"],
            "position_zone": s["position_zone"],
            "pilot_cluster": s["pilot_cluster"],
            "latitude": Decimal(s["latitude"]),
            "longitude": Decimal(s["longitude"]),
            "health_status": "OFFLINE",
            "battery_pct": 100,
            "is_active": True,
        }
        for s in STATION_DATA
    ]
    await _upsert_ignore(session, Station, station_rows, ["station_code"])

    # 5. 18 Sirene Virtual (1 per nagari)
    siren_rows = [
        {
            "siren_id": n["siren_id"],
            "nagari_id": n["nagari_id"],
            "siren_name": f"Sirine Kantor Wali {n['nagari_name']}",
            "siren_type": "SIRENE_FISIK",
            "latitude": centers[n["nagari_id"]][0],
            "longitude": centers[n["nagari_id"]][1],
            "online_status": "OFFLINE",
            "power_source": "PLN + Aki",
            "siren_token_hash": hash_token(f"{dev_token_prefix}-siren-{n['siren_id'].lower()}"),
            "is_active": True,
        }
        for n in NAGARI_DATA
    ]
    await _upsert_ignore(session, Siren, siren_rows, ["siren_id"])

    # 6. 42 Token Perangkat Sensor
    token_rows = [
        {
            "station_code": s["station_code"],
            "token_hash": hash_token(f"{dev_token_prefix}-device-{s['station_code'].lower()}"),
            "token_label": f"Token Simulator {s['station_code']}",
            "is_active": True,
            "created_by": admin_user.user_id,
        }
        for s in STATION_DATA
    ]
    await _upsert_ignore(session, DeviceToken, token_rows, ["token_hash"])

    # 7. 42 Ambang Batas Aktif (versi 1 per stasiun)
    threshold_rows = []
    for s in STATION_DATA:
        zone_cfg = ZONE_THRESHOLDS[s["position_zone"]]
        threshold_rows.append(
            {
                "station_code": s["station_code"],
                "version_no": 1,
                "waspada_rain_mm": zone_cfg["waspada_rain_mm"],
                "siaga_rain_mm": zone_cfg["siaga_rain_mm"],
                "awas_rain_mm": zone_cfg["awas_rain_mm"],
                "waspada_water_cm": zone_cfg["waspada_water_cm"],
                "siaga_water_cm": zone_cfg["siaga_water_cm"],
                "awas_water_cm": zone_cfg["awas_water_cm"],
                "approval_status": "APPROVED",
                "bpbd_approved_by": pusdalops_user.user_id,
                "is_active": True,
                "change_reason": "Nilai ambang awal default sesuai zona stasiun.",
                "created_by": admin_user.user_id,
            }
        )
    await _upsert_ignore(session, ThresholdVersion, threshold_rows, ["station_code", "version_no"])

    # 8. Templat Pesan Multikanal
    template_rows = [
        {
            **tpl,
            "is_active": True,
            "updated_by": admin_user.user_id,
        }
        for tpl in MESSAGE_TEMPLATES
    ]
    await _upsert_ignore(session, MessageTemplate, template_rows, ["template_code"])

    # 9. Kontak Hotline Publik (idempoten by label + phone_number)
    existing_contacts = set(
        (await session.execute(select(EmergencyContact.label, EmergencyContact.phone_number))).all()
    )
    for contact in EMERGENCY_CONTACTS:
        if (contact["label"], contact["phone_number"]) not in existing_contacts:
            session.add(EmergencyContact(**contact, is_active=True, updated_by=admin_user.user_id))

    # 10. Pilot Cluster 1: Warga Terpapar (WHATSAPP, SMS_ONLY, NO_PHONE)
    existing_residents = {
        (r.nagari_id, r.full_name, r.dusun_name): r
        for r in (await session.execute(select(Resident))).scalars().all()
    }
    for res in PILOT_RESIDENTS:
        key = (res["nagari_id"], res["full_name"], res["dusun_name"])
        if key not in existing_residents:
            row = Resident(**res, is_active=True, updated_by=nagari_user.user_id)
            session.add(row)
            await session.flush()
            existing_residents[key] = row

    # 11. Pilot Cluster 1: Aset Kritis
    existing_assets = set(
        (await session.execute(select(CriticalAsset.nagari_id, CriticalAsset.asset_name))).all()
    )
    for asset in PILOT_CRITICAL_ASSETS:
        if (asset["nagari_id"], asset["asset_name"]) not in existing_assets:
            session.add(CriticalAsset(**asset, is_active=True))

    # 12. Pilot Cluster 1: Titik Kumpul
    existing_points = {
        (p.nagari_id, p.point_name): p
        for p in (await session.execute(select(AssemblyPoint))).scalars().all()
    }
    for point in PILOT_ASSEMBLY_POINTS:
        key = (point["nagari_id"], point["point_name"])
        if key not in existing_points:
            ap = AssemblyPoint(**point, is_active=True)
            session.add(ap)
            await session.flush()
            existing_points[key] = ap

    # 13. Pilot Cluster 1: Jalur Evakuasi GeoJSON
    existing_routes = set(
        (await session.execute(select(EvacuationRoute.nagari_id, EvacuationRoute.route_name))).all()
    )
    for route in PILOT_EVACUATION_ROUTES:
        if (route["nagari_id"], route["route_name"]) not in existing_routes:
            ap = existing_points[(route["nagari_id"], route["assembly_point_name"])]
            session.add(
                EvacuationRoute(
                    nagari_id=route["nagari_id"],
                    assembly_point_id=ap.assembly_point_id,
                    route_name=route["route_name"],
                    geojson_geom=route["geojson_geom"],
                    length_meters=route["length_meters"],
                    estimated_minutes=route["estimated_minutes"],
                    condition_status=route["condition_status"],
                    version_no=1,
                    is_active=True,
                    updated_by=nagari_user.user_id,
                )
            )

    # 14. Pilot Cluster 1: Penugasan Relawan untuk warga NO_PHONE / rentan
    existing_assignments = set(
        (
            await session.execute(
                select(
                    VolunteerAssignment.nagari_id,
                    VolunteerAssignment.volunteer_user_id,
                    VolunteerAssignment.resident_id,
                )
            )
        ).all()
    )
    priority_targets = [
        ("NGR-01", "Darwis Dt. Rajo", "Dusun Lereng Timur", 1, "Prioritas 1: Warga tanpa ponsel."),
        ("NGR-01", "Nenek Rosma", "Dusun Lereng Timur", 1, "Prioritas 1: Lansia tinggal sendiri tanpa ponsel."),
        ("NGR-01", "M. Yunus", "Dusun Punggung Lading", 2, "Prioritas 2: Penyandang disabilitas (kursi roda)."),
    ]
    for nagari_id, full_name, dusun_name, priority, notes in priority_targets:
        resident = existing_residents[(nagari_id, full_name, dusun_name)]
        assign_key = (nagari_id, relawan_user.user_id, resident.resident_id)
        if assign_key not in existing_assignments:
            session.add(
                VolunteerAssignment(
                    nagari_id=nagari_id,
                    volunteer_user_id=relawan_user.user_id,
                    resident_id=resident.resident_id,
                    priority_level=priority,
                    is_active=True,
                    notes=notes,
                )
            )

    await session.commit()

    # Hitung ringkasan jumlah baris terkini
    counts: dict[str, int] = {}
    for label, model in [
        ("t_das", Das),
        ("t_role", Role),
        ("t_nagari", Nagari),
        ("t_user", User),
        ("t_station", Station),
        ("t_siren", Siren),
        ("t_device_token", DeviceToken),
        ("t_threshold_version", ThresholdVersion),
        ("t_message_template", MessageTemplate),
        ("t_emergency_contact", EmergencyContact),
        ("t_resident", Resident),
        ("t_critical_asset", CriticalAsset),
        ("t_assembly_point", AssemblyPoint),
        ("t_evacuation_route", EvacuationRoute),
        ("t_volunteer_assignment", VolunteerAssignment),
    ]:
        rows = (await session.execute(select(model))).scalars().all()
        counts[label] = len(rows)
    return counts


async def main() -> None:
    """Entry point CLI untuk menjalankan skrip seed."""
    try:
        async with AsyncSessionLocal() as session:
            counts = await run_seed(session)
        print("Seeding SiagaDAS selesai (idempoten):")
        for table_name, total in counts.items():
            print(f"  - {table_name}: {total}")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
