from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import AuthenticatedUser, get_device_token, require_permission
from app.core.exceptions import SiagaDASException
from app.db.session import get_db
from app.models import Alert, AlertStation, DeviceToken, Station, SyncBatch, Telemetry
from app.schemas.telemetry import (
    SyncBatchItemOut,
    SyncBatchListResponse,
    TelemetryBatchRequest,
    TelemetryBatchResponse,
    TelemetryCreateRequest,
    TelemetryCreateResponse,
)
from app.services.alert_workflow import AlertHookEvent, emit_alert_dispatch_event
from app.services.threshold_eval import (
    determine_exceeded_metric,
    evaluate_telemetry_level,
    get_active_threshold,
    get_verified_station_for_token,
)
from app.services.validation_engine import process_telemetry_cross_validation

router = APIRouter(prefix="/telemetry", tags=["Telemetri"])


@router.post("", response_model=TelemetryCreateResponse, status_code=status.HTTP_201_CREATED)
async def ingest_telemetry(
    payload: TelemetryCreateRequest,
    device_token: DeviceToken = Depends(get_device_token),
    db: AsyncSession = Depends(get_db),
) -> TelemetryCreateResponse:
    """Menerima telemetri tunggal real-time dari titik pantau sensor."""
    station = await get_verified_station_for_token(db, payload.station_code, device_token)
    threshold = await get_active_threshold(db, station.station_code)
    evaluated_level = evaluate_telemetry_level(
        rainfall_mm=payload.rainfall_mm,
        water_level_cm=payload.water_level_cm,
        threshold=threshold,
    )

    ingested_at = datetime.now(timezone.utc)
    record = Telemetry(
        station_code=station.station_code,
        recorded_at=payload.recorded_at,
        rainfall_mm=payload.rainfall_mm,
        water_level_cm=payload.water_level_cm,
        battery_pct=payload.battery_pct,
        buffered=payload.buffered,
        local_alarm_triggered=payload.local_alarm_triggered,
        is_anomaly_flag=False,
        ingested_at=ingested_at,
    )
    db.add(record)

    station.health_status = "ONLINE"
    station.last_seen_at = ingested_at
    if payload.battery_pct is not None:
        station.battery_pct = payload.battery_pct

    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise SiagaDASException(
            status_code=status.HTTP_409_CONFLICT,
            code="DUPLICATE_RECORD",
            message=(
                f"Rekaman telemetri untuk stasiun '{payload.station_code}' pada "
                f"{payload.recorded_at.isoformat()} sudah tersimpan."
            ),
        ) from exc

    outcome = await process_telemetry_cross_validation(
        db=db,
        station=station,
        telemetry_record=record,
        threshold=threshold,
        evaluated_level=evaluated_level,
        triggered_at=ingested_at,
    )

    await db.commit()
    await db.refresh(record)

    if outcome.alert_id is not None and evaluated_level == "WASPADA":
        waspada_alert = (
            await db.execute(select(Alert).where(Alert.alert_id == outcome.alert_id))
        ).scalar_one_or_none()
        if (
            waspada_alert is not None
            and waspada_alert.alert_level == "WASPADA"
            and waspada_alert.confirmation_status == "AUTO_SENT"
        ):
            await emit_alert_dispatch_event(
                AlertHookEvent(
                    event_type="ALERT_DISPATCHED",
                    alert_id=waspada_alert.alert_id,
                    das_id=waspada_alert.das_id,
                    nagari_id=waspada_alert.nagari_id,
                    alert_level=waspada_alert.alert_level,
                    source_type=waspada_alert.source_type,
                    confirmation_status=waspada_alert.confirmation_status,
                    triggered_at=waspada_alert.triggered_at,
                    resolved_at=waspada_alert.resolved_at,
                )
            )

    return TelemetryCreateResponse(
        status="ACCEPTED",
        telemetry_id=record.telemetry_id,
        station_code=record.station_code,
        recorded_at=record.recorded_at,
        is_anomaly_flag=outcome.is_anomaly_flag,
        evaluated_level=evaluated_level,
        alert_id=outcome.alert_id,
        ingested_at=record.ingested_at,
    )


@router.post("/batch", response_model=TelemetryBatchResponse, status_code=status.HTTP_200_OK)
async def ingest_telemetry_batch(
    payload: TelemetryBatchRequest,
    device_token: DeviceToken = Depends(get_device_token),
    db: AsyncSession = Depends(get_db),
) -> TelemetryBatchResponse:
    """Menyinkronkan antrean telemetri buffered pasca-offline secara idempoten."""
    station = await get_verified_station_for_token(db, payload.station_code, device_token)
    threshold = await get_active_threshold(db, station.station_code)

    received_at = datetime.now(timezone.utc)
    sorted_records = sorted(payload.records, key=lambda r: r.recorded_at)
    total_records = len(sorted_records)

    sync_batch = SyncBatch(
        station_code=station.station_code,
        total_records=total_records,
        inserted_count=0,
        duplicate_count=0,
        sync_status="RECEIVED",
        oldest_record_at=sorted_records[0].recorded_at,
        newest_record_at=sorted_records[-1].recorded_at,
        received_at=received_at,
    )
    db.add(sync_batch)
    await db.flush()

    telemetry_values = [
        {
            "station_code": station.station_code,
            "sync_batch_id": sync_batch.sync_batch_id,
            "recorded_at": rec.recorded_at,
            "rainfall_mm": rec.rainfall_mm,
            "water_level_cm": rec.water_level_cm,
            "battery_pct": rec.battery_pct,
            "buffered": rec.buffered,
            "local_alarm_triggered": rec.local_alarm_triggered,
            "is_anomaly_flag": False,
            "ingested_at": received_at,
        }
        for rec in sorted_records
    ]

    insert_stmt = (
        pg_insert(Telemetry)
        .values(telemetry_values)
        .on_conflict_do_nothing(index_elements=["station_code", "recorded_at"])
        .returning(
            Telemetry.telemetry_id,
            Telemetry.recorded_at,
            Telemetry.rainfall_mm,
            Telemetry.water_level_cm,
            Telemetry.local_alarm_triggered,
        )
    )
    inserted_rows = (await db.execute(insert_stmt)).all()

    inserted_count = len(inserted_rows)
    duplicate_count = total_records - inserted_count

    sync_batch.inserted_count = inserted_count
    sync_batch.duplicate_count = duplicate_count
    sync_batch.sync_status = "COMPLETED"

    local_edge_alerts_created: list[int] = []
    for row in inserted_rows:
        if not row.local_alarm_triggered:
            continue

        evaluated_level = evaluate_telemetry_level(
            rainfall_mm=row.rainfall_mm,
            water_level_cm=row.water_level_cm,
            threshold=threshold,
        )
        alert_level = "AWAS" if evaluated_level == "NORMAL" else evaluated_level

        alert = Alert(
            das_id=station.das_id,
            nagari_id=station.nagari_id,
            alert_level=alert_level,
            source_type="LOCAL_EDGE",
            confirmation_status="AUTO_SENT",
            validation_summary={
                "origin": "OFFLINE_BATCH_SYNC",
                "sync_batch_id": sync_batch.sync_batch_id,
                "station_code": station.station_code,
                "rainfall_mm": float(row.rainfall_mm),
                "water_level_cm": float(row.water_level_cm),
            },
            cap_identifier=f"LOCAL-EDGE-{station.station_code}-{row.telemetry_id}",
            triggered_at=row.recorded_at,
            resolved_at=received_at,
        )
        db.add(alert)
        await db.flush()
        local_edge_alerts_created.append(alert.alert_id)

        if threshold is not None:
            db.add(
                AlertStation(
                    alert_id=alert.alert_id,
                    station_code=station.station_code,
                    telemetry_id=row.telemetry_id,
                    threshold_version_id=threshold.threshold_version_id,
                    exceeded_metric=determine_exceeded_metric(
                        rainfall_mm=row.rainfall_mm,
                        water_level_cm=row.water_level_cm,
                        threshold=threshold,
                    ),
                )
            )

    station.health_status = "ONLINE"
    station.last_seen_at = received_at
    latest_battery = next(
        (rec.battery_pct for rec in reversed(sorted_records) if rec.battery_pct is not None),
        None,
    )
    if latest_battery is not None:
        station.battery_pct = latest_battery

    await db.commit()

    return TelemetryBatchResponse(
        sync_batch_id=sync_batch.sync_batch_id,
        station_code=station.station_code,
        sync_status=sync_batch.sync_status,
        total_records=sync_batch.total_records,
        inserted_count=sync_batch.inserted_count,
        duplicate_count=sync_batch.duplicate_count,
        local_edge_alerts_created=local_edge_alerts_created,
        received_at=sync_batch.received_at,
    )


@router.get("/sync-batches", response_model=SyncBatchListResponse, status_code=status.HTTP_200_OK)
async def list_sync_batches(
    station_code: str | None = Query(default=None),
    das_id: str | None = Query(default=None),
    sync_status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _user: AuthenticatedUser = Depends(require_permission("sync_batch", "R")),
    db: AsyncSession = Depends(get_db),
) -> SyncBatchListResponse:
    """Mengambil riwayat sinkronisasi batch offline dari t_sync_batch."""
    filters = []
    if station_code:
        filters.append(SyncBatch.station_code == station_code)
    if das_id:
        filters.append(Station.das_id == das_id)
    if sync_status:
        filters.append(SyncBatch.sync_status == sync_status)

    count_stmt = select(func.count(SyncBatch.sync_batch_id)).join(
        Station, SyncBatch.station_code == Station.station_code
    )
    if filters:
        count_stmt = count_stmt.where(*filters)
    total = (await db.execute(count_stmt)).scalar_one()

    stmt = (
        select(SyncBatch, Station.das_id, Station.station_name)
        .join(Station, SyncBatch.station_code == Station.station_code)
        .order_by(SyncBatch.received_at.desc(), SyncBatch.sync_batch_id.desc())
        .limit(limit)
        .offset(offset)
    )
    if filters:
        stmt = stmt.where(*filters)

    rows = (await db.execute(stmt)).all()
    items = [
        SyncBatchItemOut(
            sync_batch_id=batch.sync_batch_id,
            station_code=batch.station_code,
            das_id=row_das_id,
            station_name=row_station_name,
            total_records=batch.total_records,
            inserted_count=batch.inserted_count,
            duplicate_count=batch.duplicate_count,
            sync_status=batch.sync_status,
            oldest_record_at=batch.oldest_record_at,
            newest_record_at=batch.newest_record_at,
            received_at=batch.received_at,
        )
        for batch, row_das_id, row_station_name in rows
    ]

    return SyncBatchListResponse(total=total, items=items)
