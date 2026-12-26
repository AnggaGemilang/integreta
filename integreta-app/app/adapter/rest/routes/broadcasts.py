"""Starting a flow from the dashboard instead of waiting to be messaged.

A blast replaces the trigger message a participant would otherwise have to
type: the admin picks the numbers, and each one receives that agent's intro as
though they had typed its keyword themselves. Their next reply ("1", "LANJUT")
lands in the flow as usual, because the attempt row already exists.

Nothing is sent from this request. The blast is recorded, then handed to its
own queue - a send to 500 numbers paced at more than a second each would hold
an HTTP request open for ten minutes, and the worker is where the pacing
belongs anyway.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from rq import Queue

from app.adapter.rest.deps import tenant_container
from app.adapter.rest.dto_broadcast import (
    BroadcastIn,
    BroadcastOut,
    BroadcastPreview,
    RecipientOut,
)
from app.adapter.worker.worker import BROADCAST_QUEUE_NAME
from app.infra.redis_client import get_redis_raw
from app.wiring import Container

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/broadcasts", tags=["broadcasts"])


def _check_recipients(c: Container, numbers: list[str]) -> dict:
    """Who this blast would actually reach, worked out before it is sent.

    The admin sees these counts first. "47 selected, 3 inactive, 5 mid-flow"
    is the difference between a deliberate send and finding out afterwards."""
    registered, inactive, busy = [], [], []
    for number in numbers:
        if not c.employees.is_registered(number):
            inactive.append(number)
        elif c.attempts.get_open_attempt(number):
            busy.append(number)
        else:
            registered.append(number)
    return {"will_send": registered, "inactive": inactive, "in_another_flow": busy}


@router.post("/preview", response_model=BroadcastPreview)
def preview(payload: BroadcastIn, c: Container = Depends(tenant_container)):
    """What would happen, without anything happening."""
    split = _check_recipients(c, payload.recipients)
    return BroadcastPreview(
        total=len(payload.recipients),
        will_send=len(split["will_send"]),
        inactive=split["inactive"],
        in_another_flow=split["in_another_flow"],
    )


@router.get("", response_model=list[BroadcastOut])
def list_broadcasts(limit: int = Query(default=50, le=200), c: Container = Depends(tenant_container)):
    return c.broadcasts.list_broadcasts(limit)


@router.get("/{broadcast_id}", response_model=BroadcastOut)
def read_broadcast(broadcast_id: int, c: Container = Depends(tenant_container)):
    blast = c.broadcasts.get(broadcast_id)
    if blast is None:
        raise HTTPException(status_code=404, detail="Broadcast tidak ditemukan")
    return blast


@router.get("/{broadcast_id}/recipients", response_model=list[RecipientOut])
def read_recipients(
    broadcast_id: int,
    status: str | None = None,
    c: Container = Depends(tenant_container),
):
    if c.broadcasts.get(broadcast_id) is None:
        raise HTTPException(status_code=404, detail="Broadcast tidak ditemukan")
    return c.broadcasts.recipients(broadcast_id, status)


@router.post("", response_model=BroadcastOut, status_code=201)
def create_broadcast(payload: BroadcastIn, c: Container = Depends(tenant_container)):
    agent_id = None
    if payload.kind == "agent":
        agent = c.agents.get_agent(payload.agent_slug)
        if agent is None:
            raise HTTPException(status_code=404, detail="Agent tidak ditemukan")
        if not agent["enabled"] or agent["current_version"] is None:
            raise HTTPException(
                status_code=409,
                detail=[
                    "Agent belum aktif atau belum punya versi terbit. "
                    "Penerimanya akan dapat pesan intro lalu alurnya tidak jalan."
                ],
            )
        agent_id = agent["agent_id"]

    blast = c.broadcasts.create(
        kind=payload.kind,
        recipients=payload.recipients,
        agent_id=agent_id,
        message=payload.message,
        created_by=payload.created_by,
    )

    queue = Queue(BROADCAST_QUEUE_NAME, connection=get_redis_raw())
    queue.enqueue(
        "app.adapter.worker.broadcast_tasks.send_broadcast",
        tenant_id=c.tenant.id,
        broadcast_id=blast["id"],
        # A blast is paced, so it legitimately runs far longer than a reply.
        job_timeout=max(600, len(payload.recipients) * 10),
    )
    logger.info(
        "Broadcast queued | id=%s | tenant=%s | recipients=%d",
        blast["id"], c.tenant.slug, len(payload.recipients),
    )
    return c.broadcasts.get(blast["id"])
