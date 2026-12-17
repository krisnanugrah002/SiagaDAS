from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import AuthenticatedUser, enforce_nagari_scope
from app.core.exceptions import SiagaDASException
from app.models import Nagari


def enforce_inventory_nagari_scope(
    current_user: AuthenticatedUser,
    target_nagari_id: str,
) -> None:
    """Memastikan A3 dan A4_KOORD (jika terikat nagari) hanya mengakses nagarinya sendiri."""
    if current_user.role_code == "A3":
        enforce_nagari_scope(current_user, target_nagari_id)
    elif current_user.role_code == "A4_KOORD" and current_user.nagari_id:
        if current_user.nagari_id != target_nagari_id:
            raise SiagaDASException(
                status_code=403,
                code="FORBIDDEN",
                message="Koordinator relawan hanya dapat mengakses wilayah nagari miliknya.",
                details={
                    "user_nagari_id": current_user.nagari_id,
                    "target_nagari_id": target_nagari_id,
                },
            )


def resolve_scoped_nagari_filter(
    current_user: AuthenticatedUser,
    requested_nagari_id: str | None,
) -> str | None:
    """Mengembalikan nagari_id efektif sesuai cakupan peran pengguna."""
    if current_user.role_code == "A3" or (
        current_user.role_code == "A4_KOORD" and current_user.nagari_id
    ):
        if requested_nagari_id is not None:
            enforce_inventory_nagari_scope(current_user, requested_nagari_id)
        if not current_user.nagari_id:
            raise SiagaDASException(
                status_code=403,
                code="FORBIDDEN",
                message="Akun belum terasosiasi dengan nagari tertentu.",
            )
        return current_user.nagari_id
    return requested_nagari_id


async def get_active_nagari_or_404(db: AsyncSession, nagari_id: str) -> Nagari:
    """Mengambil master Nagari aktif atau melempar 404 jika tidak ditemukan."""
    nagari = (
        await db.execute(
            select(Nagari).where(Nagari.nagari_id == nagari_id, Nagari.is_active.is_(True))
        )
    ).scalar_one_or_none()
    if nagari is None:
        raise SiagaDASException(
            status_code=404,
            code="NOT_FOUND",
            message=f"Nagari '{nagari_id}' tidak ditemukan atau tidak aktif.",
            details={"nagari_id": nagari_id},
        )
    return nagari
