from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import get_db
from app.db.models import CreditAccount, CreditLedger
from app.security.auth import AuthenticatedUser, get_current_user

router = APIRouter(prefix="/api/credits", tags=["credits"])


@router.get("")
async def get_credits(
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=500),
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    acct = (
        await db.execute(select(CreditAccount).where(CreditAccount.user_id == user.id))
    ).scalar_one_or_none()
    entries = (
        (
            await db.execute(
                select(CreditLedger)
                .where(CreditLedger.user_id == user.id)
                .order_by(CreditLedger.created_at.desc())
                .limit(limit)
                .offset(offset)
            )
        )
        .scalars()
        .all()
    )
    return {
        "balance": acct.balance if acct else 0,
        "reserved_balance": acct.reserved_balance if acct else 0,
        "ledger": [
            {
                "id": e.id,
                "job_id": e.job_id,
                "entry_type": e.entry_type,
                "amount": e.amount,
                "reason": e.reason,
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in entries
        ],
    }
