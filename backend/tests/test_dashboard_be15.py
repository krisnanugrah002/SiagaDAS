from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.db.session import AsyncSessionLocal
from app.main import app
from app.models import (
    Alert,
    AlertDelivery,
    Das,
    Nagari,
    ReadinessReport,
    Siren,
    Station,
    Telemetry,
    User,
)


async def _login(client: AsyncClient, username: str) -> str:
    res = await client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": "SiagaDAS2026!"},
    )
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


@pytest.mark.asyncio
async def test_dashboard_summary_rbac_and_scope() -> None:
    """Memastikan RBAC (A1/A2/A3/A6/A7), penolakan A4/anonim, serta scoping A3 nagari."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        assert (await client.get("/api/v1/dashboard/summary")).status_code == 401

        a4_token = await _login(client, "relawan_indarung")
        a4_koord_token = await _login(client, "koord_relawan")
        a1_token = await _login(client, "pusdalops")
        a2_token = await _login(client, "sensor_mgr")
        a3_token = await _login(client, "nagari_indarung")
        a6_token = await _login(client, "pimpinan_mitra")
        a7_token = await _login(client, "admin_siagadas")

        for denied in (a4_token, a4_koord_token):
            res_denied = await client.get(
                "/api/v1/dashboard/summary",
                headers={"Authorization": f"Bearer {denied}"},
            )
            assert res_denied.status_code == 403

        for allowed in (a1_token, a2_token, a6_token, a7_token):
            res_ok = await client.get(
                "/api/v1/dashboard/summary",
                headers={"Authorization": f"Bearer {allowed}"},
            )
            assert res_ok.status_code == 200, res_ok.text
            body = res_ok.json()
            assert len(body["das_statuses"]) >= 3
            assert body["kpis"]["station_availability"]["total"] >= 42
            assert body["kpis"]["siren_availability"]["total"] >= 18

        # A3 otomatis ter-scope ke NGR-01 / DAS1 dan ditolak bila filter ke DAS2
        a3_ok = await client.get(
            "/api/v1/dashboard/summary",
            headers={"Authorization": f"Bearer {a3_token}"},
        )
        assert a3_ok.status_code == 200
        a3_body = a3_ok.json()
        assert a3_body["das_id"] == "DAS1"
        assert a3_body["nagari_id"] == "NGR-01"
        assert a3_body["kpis"]["nagari_activity"]["total_nagaris"] == 1

        a3_cross = await client.get(
            "/api/v1/dashboard/summary?das_id=DAS2",
            headers={"Authorization": f"Bearer {a3_token}"},
        )
        assert a3_cross.status_code == 403

        # Validasi das_id tidak ditemukan & rentang waktu terbalik
        assert (
            await client.get(
                "/api/v1/dashboard/summary?das_id=DAS9",
                headers={"Authorization": f"Bearer {a1_token}"},
            )
        ).status_code == 404

        assert (
            await client.get(
                "/api/v1/dashboard/summary?date_from=2026-12-20&date_to=2026-12-01",
                headers={"Authorization": f"Bearer {a1_token}"},
            )
        ).status_code == 400


@pytest.mark.asyncio
async def test_dashboard_summary_kpis_computed_from_postgres_with_filters() -> None:
    """Memastikan seluruh 5 KPI, status DAS, channel delivery, dan tren terhitung akurat dari PostgreSQL."""
    test_das_id = "DASB15"
    test_nagari_ids = ["NGR-B15A", "NGR-B15B"]
    test_station_codes = ["TB15-01", "TB15-02", "TB15-03", "TB15-04"]
    test_siren_ids = ["SRN-B15A", "SRN-B15B"]
    created_alert_ids: list[int] = []
    created_delivery_ids: list[int] = []
    created_readiness_ids: list[int] = []
    created_telemetry_ids: list[int] = []

    now = datetime.now(timezone.utc).replace(microsecond=0)
    # Gunakan hari ini jam 02:00 UTC (09:00 WIB) untuk alert window uji agar masuk 1 tanggal WIB
    t_base = now - timedelta(days=2)

    try:
        async with AsyncSessionLocal() as session:
            admin_id = (
                await session.execute(select(User.user_id).where(User.username == "admin_siagadas"))
            ).scalar_one()

            session.add(
                Das(
                    das_id=test_das_id,
                    das_name="DAS Uji BE15",
                    url_slug="das-uji-be15",
                    is_active=True,
                )
            )
            session.add_all(
                [
                    Nagari(
                        nagari_id=test_nagari_ids[0],
                        das_id=test_das_id,
                        nagari_name="Nagari BE15 Satu",
                        slug="nagari-be15-satu",
                        district_name="Kec. BE15",
                        pilot_cluster=1,
                        is_active=True,
                    ),
                    Nagari(
                        nagari_id=test_nagari_ids[1],
                        das_id=test_das_id,
                        nagari_name="Nagari BE15 Dua",
                        slug="nagari-be15-dua",
                        district_name="Kec. BE15",
                        pilot_cluster=1,
                        is_active=True,
                    ),
                ]
            )
            await session.flush()

            session.add_all(
                [
                    Station(
                        station_code=test_station_codes[0],
                        das_id=test_das_id,
                        nagari_id=test_nagari_ids[0],
                        station_name="Pos BE15 Online 1",
                        position_zone="HULU",
                        pilot_cluster=1,
                        latitude=Decimal("-0.910000"),
                        longitude=Decimal("100.410000"),
                        health_status="ONLINE",
                        is_active=True,
                    ),
                    Station(
                        station_code=test_station_codes[1],
                        das_id=test_das_id,
                        nagari_id=test_nagari_ids[0],
                        station_name="Pos BE15 Online 2",
                        position_zone="TENGAH",
                        pilot_cluster=1,
                        latitude=Decimal("-0.920000"),
                        longitude=Decimal("100.410000"),
                        health_status="ONLINE",
                        is_active=True,
                    ),
                    Station(
                        station_code=test_station_codes[2],
                        das_id=test_das_id,
                        nagari_id=test_nagari_ids[1],
                        station_name="Pos BE15 Offline",
                        position_zone="HILIR",
                        pilot_cluster=1,
                        latitude=Decimal("-0.930000"),
                        longitude=Decimal("100.410000"),
                        health_status="OFFLINE",
                        is_active=True,
                    ),
                    Station(
                        station_code=test_station_codes[3],
                        das_id=test_das_id,
                        nagari_id=test_nagari_ids[1],
                        station_name="Pos BE15 Flatline",
                        position_zone="HILIR",
                        pilot_cluster=1,
                        latitude=Decimal("-0.940000"),
                        longitude=Decimal("100.410000"),
                        health_status="FLATLINE",
                        is_active=True,
                    ),
                ]
            )
            session.add_all(
                [
                    Siren(
                        siren_id=test_siren_ids[0],
                        nagari_id=test_nagari_ids[0],
                        siren_name="Sirene BE15 Online",
                        siren_type="SIRENE_FISIK",
                        latitude=Decimal("-0.915000"),
                        longitude=Decimal("100.415000"),
                        online_status="ONLINE",
                        is_active=True,
                    ),
                    Siren(
                        siren_id=test_siren_ids[1],
                        nagari_id=test_nagari_ids[1],
                        siren_name="Sirene BE15 Offline",
                        siren_type="PENGERAS_SUARA",
                        latitude=Decimal("-0.935000"),
                        longitude=Decimal("100.415000"),
                        online_status="OFFLINE",
                        is_active=True,
                    ),
                ]
            )
            await session.flush()

            tel = Telemetry(
                station_code=test_station_codes[0],
                recorded_at=t_base,
                rainfall_mm=Decimal("64.50"),
                water_level_cm=Decimal("285.00"),
                battery_pct=88,
            )
            session.add(tel)
            await session.flush()
            created_telemetry_ids.append(tel.telemetry_id)

            alert_1 = Alert(
                das_id=test_das_id,
                nagari_id=test_nagari_ids[0],
                alert_level="AWAS",
                source_type="MULTI_SENSOR",
                confirmation_status="CONFIRMED",
                validation_summary={"reason": "Multi sensor BE15"},
                confirmed_by=admin_id,
                confirmed_at=t_base + timedelta(minutes=1),
                cap_identifier="CAP-BE15-1",
                is_false_alarm=False,
                triggered_at=t_base,
            )
            alert_2 = Alert(
                das_id=test_das_id,
                nagari_id=test_nagari_ids[1],
                alert_level="SIAGA",
                source_type="MANUAL",
                confirmation_status="CANCELLED_FALSE_ALARM",
                validation_summary={"reason": "False alarm BE15"},
                confirmed_by=admin_id,
                confirmed_at=t_base + timedelta(minutes=32),
                cap_identifier="CAP-BE15-2",
                is_false_alarm=True,
                triggered_at=t_base + timedelta(minutes=30),
                resolved_at=t_base + timedelta(hours=1),
            )
            # Di luar rentang default 30 hari & rentang filter khusus
            alert_old = Alert(
                das_id=test_das_id,
                nagari_id=test_nagari_ids[0],
                alert_level="WASPADA",
                source_type="AUTO_WASPADA",
                confirmation_status="AUTO_SENT",
                validation_summary={"reason": "Old alert BE15"},
                cap_identifier="CAP-BE15-OLD",
                is_false_alarm=False,
                triggered_at=now - timedelta(days=45),
                resolved_at=now - timedelta(days=44),
            )
            session.add_all([alert_1, alert_2, alert_old])
            await session.flush()
            created_alert_ids.extend([alert_1.alert_id, alert_2.alert_id, alert_old.alert_id])

            d1 = AlertDelivery(
                alert_id=alert_1.alert_id,
                channel="WHATSAPP",
                recipient_type="RESIDENT",
                delivery_status="DELIVERED",
                queued_at=t_base + timedelta(minutes=1),
                sent_at=t_base + timedelta(minutes=4),
                delivered_or_acked_at=t_base + timedelta(minutes=4, seconds=10),
            )
            d2 = AlertDelivery(
                alert_id=alert_1.alert_id,
                channel="SIREN",
                recipient_type="SIREN",
                siren_id=test_siren_ids[0],
                delivery_status="ACKED",
                queued_at=t_base + timedelta(minutes=1),
                sent_at=t_base + timedelta(minutes=6),
                delivered_or_acked_at=t_base + timedelta(minutes=6, seconds=5),
            )
            session.add_all([d1, d2])
            await session.flush()
            created_delivery_ids.extend([d1.delivery_id, d2.delivery_id])

            report = ReadinessReport(
                nagari_id=test_nagari_ids[0],
                submitted_by=admin_id,
                period_year=2026,
                period_month=12,
                route_check_status="SIAP",
                siren_check_status="NORMAL",
                volunteer_ready_count=12,
                submitted_at=t_base,
            )
            session.add(report)
            await session.flush()
            created_readiness_ids.append(report.readiness_report_id)

            await session.commit()

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            a1_token = await _login(client, "pusdalops")
            date_from_iso = (t_base - timedelta(hours=1)).isoformat()
            date_to_iso = (t_base + timedelta(hours=2)).isoformat()

            res = await client.get(
                "/api/v1/dashboard/summary",
                params={
                    "das_id": test_das_id,
                    "date_from": date_from_iso,
                    "date_to": date_to_iso,
                },
                headers={"Authorization": f"Bearer {a1_token}"},
            )
            assert res.status_code == 200, res.text
            data = res.json()

            kpis = data["kpis"]
            assert kpis["station_availability"] == {
                "total": 4,
                "online": 2,
                "offline": 1,
                "flatline": 1,
                "maintenance": 0,
                "availability_pct": 50.0,
            }
            assert kpis["siren_availability"] == {
                "total": 2,
                "online": 1,
                "offline": 1,
                "maintenance": 0,
                "online_pct": 50.0,
            }
            # Delivery 1: 4 mnt, Delivery 2: 6 mnt, Alert 2 fallback confirmed_at: 2 mnt -> avg 4.0 mnt
            assert kpis["spread_time"]["sample_count"] == 3
            assert kpis["spread_time"]["avg_spread_minutes"] == 4.0

            # Alert old (45 hari lalu) tidak terhitung di rentang filter -> 1/2 = 50.0%
            assert kpis["false_alarm_ratio"]["false_alarm_count"] == 1
            assert kpis["false_alarm_ratio"]["total_alerts"] == 2
            assert kpis["false_alarm_ratio"]["false_alarm_pct"] == 50.0

            # 1 dari 2 nagari mengirim laporan kesiapsiagaan -> 50.0%
            assert kpis["nagari_activity"]["active_nagaris"] == 1
            assert kpis["nagari_activity"]["total_nagaris"] == 2
            assert kpis["nagari_activity"]["activity_pct"] == 50.0

            # Status DAS
            assert len(data["das_statuses"]) == 1
            das_st = data["das_statuses"][0]
            assert das_st["das_id"] == test_das_id
            assert das_st["risk_level"] == "AWAS"
            assert das_st["active_alert_count"] == 1
            assert das_st["latest_max_rain_mm"] == 64.5
            assert das_st["latest_max_water_cm"] == 285.0

            # Delivery channel stats (stacked bar)
            by_ch = {item["channel"]: item for item in data["delivery_channel_stats"]}
            assert by_ch["WHATSAPP"]["delivered"] == 1
            assert by_ch["SIREN"]["acked"] == 1

            # Alert trend
            assert len(data["alert_trends"]) >= 1
            assert sum(t["total_alerts"] for t in data["alert_trends"]) == 2
            assert sum(t["false_alarm_count"] for t in data["alert_trends"]) == 1

            # Jika rentang waktu diperluas ke 60 hari ke belakang, alert_old ikut terhitung -> 3 alerts
            res_wide = await client.get(
                "/api/v1/dashboard/summary",
                params={
                    "das_id": test_das_id,
                    "date_from": (now - timedelta(days=60)).isoformat(),
                    "date_to": now.isoformat(),
                },
                headers={"Authorization": f"Bearer {a1_token}"},
            )
            assert res_wide.status_code == 200
            assert res_wide.json()["kpis"]["false_alarm_ratio"]["total_alerts"] == 3
    finally:
        async with AsyncSessionLocal() as session:
            if created_delivery_ids:
                await session.execute(
                    delete(AlertDelivery).where(AlertDelivery.delivery_id.in_(created_delivery_ids))
                )
            if created_alert_ids:
                await session.execute(delete(Alert).where(Alert.alert_id.in_(created_alert_ids)))
            if created_readiness_ids:
                await session.execute(
                    delete(ReadinessReport).where(
                        ReadinessReport.readiness_report_id.in_(created_readiness_ids)
                    )
                )
            if created_telemetry_ids:
                await session.execute(
                    delete(Telemetry).where(Telemetry.telemetry_id.in_(created_telemetry_ids))
                )
            await session.execute(delete(Siren).where(Siren.siren_id.in_(test_siren_ids)))
            await session.execute(delete(Station).where(Station.station_code.in_(test_station_codes)))
            await session.execute(delete(Nagari).where(Nagari.nagari_id.in_(test_nagari_ids)))
            await session.execute(delete(Das).where(Das.das_id == test_das_id))
            await session.commit()
