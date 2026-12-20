"""Strict Pydantic request schemas for Signary shared identity endpoints."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

PlatformType = Literal["windows_tauri", "android_native", "web", "unknown"]
PreferredHandType = Literal["unspecified", "left", "right"]


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    email: Annotated[str, Field(min_length=3, max_length=254)]
    password: Annotated[str, Field(min_length=1, max_length=128)]
    display_name: Annotated[str, Field(min_length=1, max_length=100, alias="displayName")]
    device_name: Annotated[str, Field(default="Signary client", max_length=120, alias="deviceName")] = (
        "Signary client"
    )
    platform: PlatformType = "unknown"
    issue_cookie: Annotated[bool, Field(default=False, alias="issueCookie")] = False


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    email: Annotated[str, Field(min_length=3, max_length=254)]
    password: Annotated[str, Field(min_length=1, max_length=128)]
    device_name: Annotated[str, Field(default="Signary client", max_length=120, alias="deviceName")] = (
        "Signary client"
    )
    platform: PlatformType = "unknown"
    issue_cookie: Annotated[bool, Field(default=False, alias="issueCookie")] = False


class RefreshRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    refresh_token: Annotated[str | None, Field(default=None, min_length=16, max_length=512, alias="refreshToken")] = (
        None
    )
    issue_cookie: Annotated[bool, Field(default=False, alias="issueCookie")] = False


class LogoutRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    all_devices: Annotated[bool, Field(default=False, alias="allDevices")] = False


class ProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    display_name: Annotated[str | None, Field(default=None, min_length=1, max_length=100, alias="displayName")] = None
    preferred_hand: Annotated[PreferredHandType | None, Field(default=None, alias="preferredHand")] = None
    bio: Annotated[str | None, Field(default=None, max_length=240)] = None


class PasswordChangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    current_password: Annotated[str, Field(min_length=1, max_length=128, alias="currentPassword")]
    new_password: Annotated[str, Field(min_length=1, max_length=128, alias="newPassword")]
    revoke_other_sessions: Annotated[bool, Field(default=True, alias="revokeOtherSessions")] = True


class VerificationRequestBody(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    email: Annotated[str | None, Field(default=None, min_length=3, max_length=254)] = None


class VerificationConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    token: Annotated[str, Field(min_length=16, max_length=512)]


class PasswordResetRequestBody(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    email: Annotated[str, Field(min_length=3, max_length=254)]


class PasswordResetConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    token: Annotated[str, Field(min_length=16, max_length=512)]
    new_password: Annotated[str, Field(min_length=1, max_length=128, alias="newPassword")]
