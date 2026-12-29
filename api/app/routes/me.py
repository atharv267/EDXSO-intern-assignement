from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.db.base import get_db
from app.db.models import CreditAccount
from app.domain.pricing import compute_job_credit_cost
from app.security.auth import AuthenticatedUser, get_current_user

router = APIRouter(prefix="/api", tags=["me"])


@router.get("/me")
async def get_me(
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    acct = (
        await db.execute(select(CreditAccount).where(CreditAccount.user_id == user.id))
    ).scalar_one_or_none()
    return {
        "user_id": user.id,
        "display_name": user.display_name,
        "role": user.role,
        "balance": acct.balance if acct else 0,
        "reserved_balance": acct.reserved_balance if acct else 0,
        "job_credit_cost": compute_job_credit_cost(settings),
    }
