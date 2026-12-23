"""HTTP endpoints for account settings and versioned cloud-processing consent."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from mixi.planning_core.settings_service import UserSettingsPatch, UserSettingsService
from mixi.shared.auth import AuthenticatedPrincipal, get_current_principal
from mixi.shared.db import get_planning_session
from mixi.shared.planning_contracts import UserSettingsSnapshot

router = APIRouter(prefix="/api/v1", tags=["settings"])


def _build_settings_service(
    request: Request,
    session: AsyncSession = Depends(get_planning_session),
) -> UserSettingsService:
    consent_version: str = request.app.state.settings.cloud_vision_consent_version
    return UserSettingsService(session, current_consent_version=consent_version)


@router.get("/settings", response_model=UserSettingsSnapshot)
async def get_settings(
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    service: UserSettingsService = Depends(_build_settings_service),
) -> UserSettingsSnapshot:
    return await service.get_settings(principal.user_id)


@router.patch("/settings", response_model=UserSettingsSnapshot)
async def update_settings(
    patch: UserSettingsPatch,
    principal: AuthenticatedPrincipal = Depends(get_current_principal),
    service: UserSettingsService = Depends(_build_settings_service),
) -> UserSettingsSnapshot:
    return await service.update_settings(principal.user_id, patch)
