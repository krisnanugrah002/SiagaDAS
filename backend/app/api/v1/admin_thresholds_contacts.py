from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import AuthenticatedUser, require_permission
from app.core.exceptions import SiagaDASException
from app.db.session import get_db
from app.models import EmergencyContact, Station, ThresholdVersion
from app.schemas.admin import (
    EmergencyContactCreateRequest,
    EmergencyContactListResponse,
    EmergencyContactOut,
    EmergencyContactUpdateRequest,
    ThresholdActivateRequest,
    ThresholdActivateResponse,
    ThresholdCreateRequest,
    ThresholdUpdateRequest,
    ThresholdVersionListResponse,
    ThresholdVersionOut,
    _validate_threshold_order,
)
from app.services.admin_audit import ensure_das_and_nagari_scope, record_admin_audit

thresholds_router = APIRouter(prefix="/thresholds", tags=["Administrasi Ambang Batas"])
emergency_contacts_router = APIRouter(prefix="/emergency-contacts", tags=["Kontak Hotline Darurat"])


def _to_threshold_out(threshold: ThresholdVersion) -> ThresholdVersionOut:
    return ThresholdVersionOut(
        threshold_version_id=threshold.threshold_version_id,
        station_code=threshold.station_code,
        version_no=threshold.version_no,
        waspada_rain_mm=float(threshold.waspada_rain_mm),
        siaga_rain_mm=float(threshold.siaga_rain_mm),
        awas_rain_mm=float(threshold.awas_rain_mm),
        waspada_water_cm=float(threshold.waspada_water_cm),
        siaga_water_cm=float(threshold.siaga_water_cm),
        awas_water_cm=float(threshold.awas_water_cm),
        approval_status=threshold.approval_status,  # type: ignore[arg-type]
        bpbd_approved_by=threshold.bpbd_approved_by,
        dpu_approval_ref=threshold.dpu_approval_ref,
        bmkg_approval_ref=threshold.bmkg_approval_ref,
        effective_from=threshold.effective_from,
        effective_to=threshold.effective_to,
        is_active=threshold.is_active,
        change_reason=threshold.change_reason,
        created_by=threshold.created_by,
        created_at=threshold.created_at,
    )


def _snapshot_threshold(threshold: ThresholdVersion) -> dict[str, Any]:
    return {
        "threshold_version_id": threshold.threshold_version_id,
        "station_code": threshold.station_code,
        "version_no": threshold.version_no,
        "waspada_rain_mm": threshold.waspada_rain_mm,
        "siaga_rain_mm": threshold.siaga_rain_mm,
        "awas_rain_mm": threshold.awas_rain_mm,
        "waspada_water_cm": threshold.waspada_water_cm,
        "siaga_water_cm": threshold.siaga_water_cm,
        "awas_water_cm": threshold.awas_water_cm,
        "approval_status": threshold.approval_status,
        "bpbd_approved_by": threshold.bpbd_approved_by,
        "dpu_approval_ref": threshold.dpu_approval_ref,
        "bmkg_approval_ref": threshold.bmkg_approval_ref,
        "effective_from": threshold.effective_from,
        "effective_to": threshold.effective_to,
        "is_active": threshold.is_active,
        "change_reason": threshold.change_reason,
    }


def _to_contact_out(contact: EmergencyContact) -> EmergencyContactOut:
    return EmergencyContactOut(
        contact_id=contact.contact_id,
        das_id=contact.das_id,
        nagari_id=contact.nagari_id,
        label=contact.label,
        phone_number=contact.phone_number,
        category=contact.category,  # type: ignore[arg-type]
        display_order=contact.display_order,
        is_active=contact.is_active,
        updated_by=contact.updated_by,
        updated_at=contact.updated_at,
    )


def _snapshot_contact(contact: EmergencyContact) -> dict[str, Any]:
    return {
        "contact_id": contact.contact_id,
        "das_id": contact.das_id,
        "nagari_id": contact.nagari_id,
        "label": contact.label,
        "phone_number": contact.phone_number,
        "category": contact.category,
        "display_order": contact.display_order,
        "is_active": contact.is_active,
    }


async def _get_threshold_or_404(db: AsyncSession, threshold_version_id: int) -> ThresholdVersion:
    threshold = await db.get(ThresholdVersion, threshold_version_id)
    if threshold is None:
        raise SiagaDASException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="NOT_FOUND",
            message=f"Versi ambang batas ID {threshold_version_id} tidak ditemukan.",
        )
    return threshold


async def _activate_threshold_and_supersede(
    db: AsyncSession,
    threshold: ThresholdVersion,
    *,
    current_user: AuthenticatedUser,
    request: Request | None,
) -> list[int]:
    """Mengaktifkan versi ambang baru dan menandai versi aktif sebelumnya sebagai SUPERSEDED."""
    now = datetime.now(timezone.utc)
    previous_versions = (
        await db.execute(
            select(ThresholdVersion).where(
                ThresholdVersion.station_code == threshold.station_code,
                ThresholdVersion.threshold_version_id != threshold.threshold_version_id,
                or_(
                    ThresholdVersion.is_active.is_(True),
                    ThresholdVersion.approval_status == "APPROVED",
                ),
            )
        )
    ).scalars().all()

    superseded_ids: list[int] = []
    for prev in previous_versions:
        old_prev = _snapshot_threshold(prev)
        prev.approval_status = "SUPERSEDED"
        prev.is_active = False
        if prev.effective_to is None:
            prev.effective_to = now
        superseded_ids.append(prev.threshold_version_id)
        record_admin_audit(
            db,
            current_user=current_user,
            action_type="THRESHOLD_SUPERSEDED",
            entity_name="t_threshold_version",
            entity_id=str(prev.threshold_version_id),
            old_value=old_prev,
            new_value=_snapshot_threshold(prev),
            request=request,
        )

    old_target = _snapshot_threshold(threshold)
    threshold.approval_status = "APPROVED"
    threshold.is_active = True
    threshold.bpbd_approved_by = current_user.user_id
    threshold.effective_from = now
    threshold.effective_to = None

    record_admin_audit(
        db,
        current_user=current_user,
        action_type="THRESHOLD_ACTIVATED",
        entity_name="t_threshold_version",
        entity_id=str(threshold.threshold_version_id),
        old_value=old_target,
        new_value=_snapshot_threshold(threshold),
        request=request,
    )
    return superseded_ids


# ---------------------------------------------------------------------------
# Threshold Version Endpoints (/thresholds)
# ---------------------------------------------------------------------------


@thresholds_router.get("", response_model=ThresholdVersionListResponse, status_code=status.HTTP_200_OK)
async def list_thresholds(
    station_code: str | None = Query(default=None),
    approval_status: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    _user: AuthenticatedUser = Depends(require_permission("threshold", "R")),
    db: AsyncSession = Depends(get_db),
) -> ThresholdVersionListResponse:
    """Mengambil daftar riwayat versi ambang batas stasiun tanpa menghapus histori lama."""
    stmt = select(ThresholdVersion)
    if station_code:
        stmt = stmt.where(ThresholdVersion.station_code == station_code.strip())
    if approval_status:
        stmt = stmt.where(ThresholdVersion.approval_status == approval_status.strip())
    if is_active is not None:
        stmt = stmt.where(ThresholdVersion.is_active.is_(is_active))

    rows = (
        await db.execute(
            stmt.order_by(ThresholdVersion.station_code.asc(), ThresholdVersion.version_no.desc())
        )
    ).scalars().all()
    items = [_to_threshold_out(row) for row in rows]
    return ThresholdVersionListResponse(total=len(items), items=items)


@thresholds_router.get(
    "/{threshold_version_id}",
    response_model=ThresholdVersionOut,
    status_code=status.HTTP_200_OK,
)
async def get_threshold_detail(
    threshold_version_id: int,
    _user: AuthenticatedUser = Depends(require_permission("threshold", "R")),
    db: AsyncSession = Depends(get_db),
) -> ThresholdVersionOut:
    """Mengambil detail satu versi ambang batas."""
    return _to_threshold_out(await _get_threshold_or_404(db, threshold_version_id))


@thresholds_router.post("", response_model=ThresholdVersionOut, status_code=status.HTTP_201_CREATED)
async def create_threshold_version(
    payload: ThresholdCreateRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission("threshold", "C")),
    db: AsyncSession = Depends(get_db),
) -> ThresholdVersionOut:
    """Membuat versi ambang batas baru (DRAFT secara default, atau langsung aktif bila activate_immediately=true)."""
    station = await db.get(Station, payload.station_code)
    if station is None:
        raise SiagaDASException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="NOT_FOUND",
            message=f"Titik pantau '{payload.station_code}' tidak ditemukan.",
        )

    max_version = (
        await db.execute(
            select(func.max(ThresholdVersion.version_no)).where(
                ThresholdVersion.station_code == payload.station_code
            )
        )
    ).scalar_one_or_none()
    next_version = int(max_version or 0) + 1

    threshold = ThresholdVersion(
        station_code=payload.station_code,
        version_no=next_version,
        waspada_rain_mm=payload.waspada_rain_mm,
        siaga_rain_mm=payload.siaga_rain_mm,
        awas_rain_mm=payload.awas_rain_mm,
        waspada_water_cm=payload.waspada_water_cm,
        siaga_water_cm=payload.siaga_water_cm,
        awas_water_cm=payload.awas_water_cm,
        approval_status="DRAFT",
        dpu_approval_ref=payload.dpu_approval_ref,
        bmkg_approval_ref=payload.bmkg_approval_ref,
        is_active=False,
        change_reason=payload.change_reason,
        created_by=current_user.user_id,
    )
    db.add(threshold)
    await db.flush()

    record_admin_audit(
        db,
        current_user=current_user,
        action_type="THRESHOLD_CREATED",
        entity_name="t_threshold_version",
        entity_id=str(threshold.threshold_version_id),
        old_value=None,
        new_value=_snapshot_threshold(threshold),
        request=request,
    )

    if payload.activate_immediately:
        await _activate_threshold_and_supersede(
            db,
            threshold,
            current_user=current_user,
            request=request,
        )

    await db.commit()
    await db.refresh(threshold)
    return _to_threshold_out(threshold)


@thresholds_router.patch(
    "/{threshold_version_id}",
    response_model=ThresholdVersionOut,
    status_code=status.HTTP_200_OK,
)
async def update_draft_threshold_version(
    threshold_version_id: int,
    payload: ThresholdUpdateRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission("threshold", "U")),
    db: AsyncSession = Depends(get_db),
) -> ThresholdVersionOut:
    """Memperbarui versi ambang batas berstatus DRAFT sebelum diaktifkan."""
    threshold = await _get_threshold_or_404(db, threshold_version_id)
    if threshold.approval_status != "DRAFT":
        raise SiagaDASException(
            status_code=status.HTTP_409_CONFLICT,
            code="THRESHOLD_NOT_DRAFT",
            message=(
                f"Versi ambang v{threshold.version_no} berstatus '{threshold.approval_status}' "
                "dan tidak dapat diubah langsung; buat versi baru untuk perubahan ambang."
            ),
        )

    old_value = _snapshot_threshold(threshold)

    next_waspada_rain = (
        payload.waspada_rain_mm if payload.waspada_rain_mm is not None else float(threshold.waspada_rain_mm)
    )
    next_siaga_rain = (
        payload.siaga_rain_mm if payload.siaga_rain_mm is not None else float(threshold.siaga_rain_mm)
    )
    next_awas_rain = (
        payload.awas_rain_mm if payload.awas_rain_mm is not None else float(threshold.awas_rain_mm)
    )
    next_waspada_water = (
        payload.waspada_water_cm if payload.waspada_water_cm is not None else float(threshold.waspada_water_cm)
    )
    next_siaga_water = (
        payload.siaga_water_cm if payload.siaga_water_cm is not None else float(threshold.siaga_water_cm)
    )
    next_awas_water = (
        payload.awas_water_cm if payload.awas_water_cm is not None else float(threshold.awas_water_cm)
    )

    try:
        _validate_threshold_order(
            next_waspada_rain,
            next_siaga_rain,
            next_awas_rain,
            next_waspada_water,
            next_siaga_water,
            next_awas_water,
        )
    except ValueError as exc:
        raise SiagaDASException(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="VALIDATION_ERROR",
            message=str(exc),
        ) from exc

    threshold.waspada_rain_mm = next_waspada_rain
    threshold.siaga_rain_mm = next_siaga_rain
    threshold.awas_rain_mm = next_awas_rain
    threshold.waspada_water_cm = next_waspada_water
    threshold.siaga_water_cm = next_siaga_water
    threshold.awas_water_cm = next_awas_water
    if "dpu_approval_ref" in payload.model_fields_set:
        threshold.dpu_approval_ref = payload.dpu_approval_ref
    if "bmkg_approval_ref" in payload.model_fields_set:
        threshold.bmkg_approval_ref = payload.bmkg_approval_ref
    if payload.change_reason is not None:
        threshold.change_reason = payload.change_reason

    record_admin_audit(
        db,
        current_user=current_user,
        action_type="THRESHOLD_UPDATED",
        entity_name="t_threshold_version",
        entity_id=str(threshold.threshold_version_id),
        old_value=old_value,
        new_value=_snapshot_threshold(threshold),
        request=request,
    )
    await db.commit()
    await db.refresh(threshold)
    return _to_threshold_out(threshold)


@thresholds_router.post(
    "/{threshold_version_id}/activate",
    response_model=ThresholdActivateResponse,
    status_code=status.HTTP_200_OK,
)
async def activate_threshold_version(
    threshold_version_id: int,
    request: Request,
    payload: ThresholdActivateRequest | None = None,
    current_user: AuthenticatedUser = Depends(require_permission("threshold", "E")),
    db: AsyncSession = Depends(get_db),
) -> ThresholdActivateResponse:
    """Mengaktifkan versi ambang baru dan menandai versi aktif sebelumnya sebagai SUPERSEDED."""
    threshold = await _get_threshold_or_404(db, threshold_version_id)
    if threshold.approval_status == "APPROVED" and threshold.is_active:
        raise SiagaDASException(
            status_code=status.HTTP_409_CONFLICT,
            code="THRESHOLD_ALREADY_ACTIVE",
            message=f"Versi ambang v{threshold.version_no} sudah berstatus aktif.",
        )
    if threshold.approval_status != "DRAFT":
        raise SiagaDASException(
            status_code=status.HTTP_409_CONFLICT,
            code="INVALID_THRESHOLD_TRANSITION",
            message=(
                f"Hanya versi berstatus DRAFT yang dapat diaktifkan (status saat ini: {threshold.approval_status})."
            ),
        )

    if payload is not None:
        if "dpu_approval_ref" in payload.model_fields_set:
            threshold.dpu_approval_ref = payload.dpu_approval_ref
        if "bmkg_approval_ref" in payload.model_fields_set:
            threshold.bmkg_approval_ref = payload.bmkg_approval_ref

    superseded_ids = await _activate_threshold_and_supersede(
        db,
        threshold,
        current_user=current_user,
        request=request,
    )
    await db.commit()
    await db.refresh(threshold)
    return ThresholdActivateResponse(
        activated=_to_threshold_out(threshold),
        superseded_version_ids=superseded_ids,
    )


# ---------------------------------------------------------------------------
# Emergency Contact Endpoints (/emergency-contacts)
# ---------------------------------------------------------------------------


@emergency_contacts_router.get(
    "",
    response_model=EmergencyContactListResponse,
    status_code=status.HTTP_200_OK,
)
async def list_emergency_contacts(
    das_id: str | None = Query(default=None),
    nagari_id: str | None = Query(default=None),
    category: str | None = Query(default=None),
    include_inactive: bool = Query(default=False),
    db: AsyncSession = Depends(get_db),
) -> EmergencyContactListResponse:
    """Mengambil daftar kontak hotline darurat resmi (publik tanpa wajib login)."""
    stmt = select(EmergencyContact)
    if das_id:
        stmt = stmt.where(EmergencyContact.das_id == das_id.strip())
    if nagari_id:
        stmt = stmt.where(EmergencyContact.nagari_id == nagari_id.strip())
    if category:
        stmt = stmt.where(EmergencyContact.category == category.strip())
    if not include_inactive:
        stmt = stmt.where(EmergencyContact.is_active.is_(True))

    rows = (
        await db.execute(
            stmt.order_by(EmergencyContact.display_order.asc(), EmergencyContact.contact_id.asc())
        )
    ).scalars().all()
    items = [_to_contact_out(row) for row in rows]
    return EmergencyContactListResponse(total=len(items), items=items)


@emergency_contacts_router.get(
    "/{contact_id}",
    response_model=EmergencyContactOut,
    status_code=status.HTTP_200_OK,
)
async def get_emergency_contact_detail(
    contact_id: int,
    db: AsyncSession = Depends(get_db),
) -> EmergencyContactOut:
    """Mengambil detail satu kontak hotline darurat."""
    contact = await db.get(EmergencyContact, contact_id)
    if contact is None:
        raise SiagaDASException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="NOT_FOUND",
            message=f"Kontak darurat ID {contact_id} tidak ditemukan.",
        )
    return _to_contact_out(contact)


@emergency_contacts_router.post(
    "",
    response_model=EmergencyContactOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_emergency_contact(
    payload: EmergencyContactCreateRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission("master_data", "C")),
    db: AsyncSession = Depends(get_db),
) -> EmergencyContactOut:
    """Menambahkan kontak hotline darurat resmi dan mencatat audit log."""
    _, nagari = await ensure_das_and_nagari_scope(
        db,
        das_id=payload.das_id,
        nagari_id=payload.nagari_id,
    )
    resolved_das = payload.das_id if payload.das_id is not None else (nagari.das_id if nagari else None)

    contact = EmergencyContact(
        das_id=resolved_das,
        nagari_id=payload.nagari_id,
        label=payload.label,
        phone_number=payload.phone_number,
        category=payload.category,
        display_order=payload.display_order,
        is_active=payload.is_active,
        updated_by=current_user.user_id,
    )
    db.add(contact)
    await db.flush()

    record_admin_audit(
        db,
        current_user=current_user,
        action_type="EMERGENCY_CONTACT_CREATED",
        entity_name="t_emergency_contact",
        entity_id=str(contact.contact_id),
        old_value=None,
        new_value=_snapshot_contact(contact),
        request=request,
    )
    await db.commit()
    await db.refresh(contact)
    return _to_contact_out(contact)


@emergency_contacts_router.patch(
    "/{contact_id}",
    response_model=EmergencyContactOut,
    status_code=status.HTTP_200_OK,
)
async def update_emergency_contact(
    contact_id: int,
    payload: EmergencyContactUpdateRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission("master_data", "U")),
    db: AsyncSession = Depends(get_db),
) -> EmergencyContactOut:
    """Memperbarui kontak hotline darurat dan mencatat audit log."""
    contact = await db.get(EmergencyContact, contact_id)
    if contact is None:
        raise SiagaDASException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="NOT_FOUND",
            message=f"Kontak darurat ID {contact_id} tidak ditemukan.",
        )

    old_value = _snapshot_contact(contact)
    next_das = payload.das_id if "das_id" in payload.model_fields_set else contact.das_id
    next_nagari = payload.nagari_id if "nagari_id" in payload.model_fields_set else contact.nagari_id
    _, nagari = await ensure_das_and_nagari_scope(db, das_id=next_das, nagari_id=next_nagari)
    if next_das is None and nagari is not None:
        next_das = nagari.das_id

    contact.das_id = next_das
    contact.nagari_id = next_nagari
    if payload.label is not None:
        contact.label = payload.label
    if payload.phone_number is not None:
        contact.phone_number = payload.phone_number
    if payload.category is not None:
        contact.category = payload.category
    if payload.display_order is not None:
        contact.display_order = payload.display_order
    if payload.is_active is not None:
        contact.is_active = payload.is_active
    contact.updated_by = current_user.user_id
    contact.updated_at = datetime.now(timezone.utc)

    record_admin_audit(
        db,
        current_user=current_user,
        action_type="EMERGENCY_CONTACT_UPDATED",
        entity_name="t_emergency_contact",
        entity_id=str(contact.contact_id),
        old_value=old_value,
        new_value=_snapshot_contact(contact),
        request=request,
    )
    await db.commit()
    await db.refresh(contact)
    return _to_contact_out(contact)


@emergency_contacts_router.delete(
    "/{contact_id}",
    response_model=EmergencyContactOut,
    status_code=status.HTTP_200_OK,
)
async def deactivate_emergency_contact(
    contact_id: int,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_permission("master_data", "D")),
    db: AsyncSession = Depends(get_db),
) -> EmergencyContactOut:
    """Menonaktifkan kontak hotline darurat (soft-deactivate)."""
    contact = await db.get(EmergencyContact, contact_id)
    if contact is None:
        raise SiagaDASException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="NOT_FOUND",
            message=f"Kontak darurat ID {contact_id} tidak ditemukan.",
        )

    old_value = _snapshot_contact(contact)
    contact.is_active = False
    contact.updated_by = current_user.user_id
    contact.updated_at = datetime.now(timezone.utc)

    record_admin_audit(
        db,
        current_user=current_user,
        action_type="EMERGENCY_CONTACT_DEACTIVATED",
        entity_name="t_emergency_contact",
        entity_id=str(contact.contact_id),
        old_value=old_value,
        new_value=_snapshot_contact(contact),
        request=request,
    )
    await db.commit()
    await db.refresh(contact)
    return _to_contact_out(contact)
