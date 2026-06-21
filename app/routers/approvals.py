from typing import List

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app import schemas
from app.database import get_db
from app.deps import get_approver_user, get_admin_user
from app.models import User
from app.services import ApprovalService, VersionService, ApprovalFlowService

router = APIRouter(prefix="/approvals", tags=["approvals"])


@router.get("/pending", response_model=List[schemas.DocumentVersionSummary])
def list_pending_approvals(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_approver_user),
):
    return VersionService.list_pending_approvals(db, current_user)


@router.post("/versions/{version_id}", response_model=schemas.DocumentVersion)
def review_version(
    version_id: int,
    payload: schemas.ApprovalRequest,
    db: Session = Depends(get_db),
    approver: User = Depends(get_approver_user),
):
    return ApprovalService.approve_version(db, version_id, payload, approver)


@router.post("/versions/{version_id}/publish", response_model=schemas.DocumentVersion)
def publish_version(
    version_id: int,
    payload: schemas.PublishRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_approver_user),
):
    return VersionService.publish_version(
        db, version_id, current_user,
        scheduled_publish_at=payload.scheduled_publish_at,
    )


@router.get("/flows", response_model=List[schemas.ApprovalFlow])
def list_approval_flows(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_admin_user),
):
    return ApprovalFlowService.list_flows(db)


@router.post("/flows", response_model=schemas.ApprovalFlow, status_code=201)
def create_approval_flow(
    payload: schemas.ApprovalFlowCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_admin_user),
):
    return ApprovalFlowService.create_flow(db, payload)


@router.patch("/flows/{flow_id}", response_model=schemas.ApprovalFlow)
def update_approval_flow(
    flow_id: int,
    payload: schemas.ApprovalFlowUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_admin_user),
):
    return ApprovalFlowService.update_flow(db, flow_id, payload)


@router.delete("/flows/{flow_id}", status_code=204)
def delete_approval_flow(
    flow_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_admin_user),
):
    ApprovalFlowService.delete_flow(db, flow_id)
    return None


@router.post("/publish-scheduled", tags=["系统"])
def publish_scheduled(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_admin_user),
):
    count = VersionService.execute_scheduled_publishes(db)
    return {"published_count": count}
