"""Perfil del usuario autenticado (claims del access token)."""
from fastapi import APIRouter, Depends

from app.security import CurrentUser, get_current_user

router = APIRouter(tags=["me"])


@router.get("/me")
async def me(user: CurrentUser = Depends(get_current_user)) -> dict:
    return {
        "id": str(user.user_id),
        "profile": user.profile,
        "companyId": user.company_id,
    }
