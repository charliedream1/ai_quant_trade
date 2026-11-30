"""Existing administrator boundary protects pairing, grants and login state."""

from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from src.api.route_guards import ValidatedRoute
from src.api.schemas.common import ok
from src.channels.management import ChannelManagement

from .file_previews import require_same_origin

router = APIRouter(
    prefix="/channels", tags=["消息渠道"], dependencies=[Depends(require_same_origin)], route_class=ValidatedRoute
)


class Toggle(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool


class Grant(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(default="", max_length=32)
    permissions: list[Literal["query", "ask", "run", "cancel", "schedule", "push"]] = Field(
        default_factory=list, max_length=6
    )
    sources: list[str] = Field(default_factory=list, max_length=16)
    severities: list[str] = Field(default_factory=list, max_length=4)
    libraries: list[str] = Field(default_factory=list, max_length=32)
    templates: list[str] = Field(default_factory=list, max_length=32)


@router.get("")
def status():
    return ok(ChannelManagement().snapshot())


@router.post("/gateway")
def gateway(payload: Toggle):
    return ok(ChannelManagement().gateway(payload.enabled))


@router.post("/{channel}/enabled")
def channel(channel: Literal["weixin", "feishu", "wecom"], payload: Toggle):
    return ok(ChannelManagement().channel(channel, payload.enabled))


@router.post("/bindings/{identifier}/approve")
def approve(identifier: str, payload: Grant):
    grants = payload.model_dump(exclude={"code"})
    if any(len(value) > 128 for field in grants.values() for value in field):
        raise ValueError("Grant value too long")
    return ok(ChannelManagement().store.grant(identifier, payload.code, grants))


@router.post("/bindings/{identifier}/revoke")
def revoke(identifier: str):
    ChannelManagement().store.revoke(identifier)
    return ok({"revoked": True})


@router.post("/bindings/{identifier}/test")
def test(identifier: str):
    return ok(ChannelManagement().test_message(identifier))


@router.post("/weixin/login/{action}")
def login(action: Literal["begin", "poll", "cancel"]):
    return ok(ChannelManagement().login(action))
