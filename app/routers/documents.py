from typing import List, Optional
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app import schemas, models
from app.database import get_db
from app.deps import get_current_user, get_admin_user
from app.models import User, VersionStatus, DocumentVersion, DocumentStatus
from app.services import DocumentService, VersionService

router = APIRouter(prefix="/documents", tags=["documents"])


def _filter_versions_for_user(
    versions: List[DocumentVersion], current_user: User
) -> List[DocumentVersion]:
    if current_user.role in (models.UserRole.APPROVER, models.UserRole.ADMIN):
        return versions
    result = []
    for v in versions:
        if v.status in (VersionStatus.PUBLISHED, VersionStatus.ARCHIVED):
            result.append(v)
        elif v.created_by == current_user.id:
            result.append(v)
    return result


def _build_document_summary(doc, current_user: User) -> schemas.DocumentSummary:
    visible_versions = _filter_versions_for_user(doc.versions, current_user)
    latest = visible_versions[0] if visible_versions else None
    published = doc.published_version
    return schemas.DocumentSummary(
        id=doc.id,
        title=doc.title,
        description=doc.description,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
        published_version=schemas.DocumentVersionSummary.model_validate(published) if published else None,
        latest_version=schemas.DocumentVersionSummary.model_validate(latest) if latest else None,
    )


@router.get("", response_model=schemas.PaginatedResponse[schemas.DocumentSummary])
def list_documents(
    include_all: bool = Query(False, description="是否包含无已发布版本的文档及已作废文档"),
    title: Optional[str] = Query(None, description="按标题搜索（模糊匹配）"),
    created_by: Optional[int] = Query(None, description="按创建人 ID 筛选"),
    status: Optional[DocumentStatus] = Query(None, description="按文档状态筛选"),
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(20, ge=1, le=100, description="每页数量"),
    sort_by: str = Query("updated_at", description="排序字段"),
    sort_order: str = Query("desc", description="排序方向：asc 或 desc"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    docs, total = DocumentService.list_documents(
        db, current_user,
        include_all=include_all,
        title=title,
        created_by=created_by,
        status=status,
        page=page,
        page_size=page_size,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    items = []
    for doc in docs:
        summary = _build_document_summary(doc, current_user)
        if not include_all and current_user.role == models.UserRole.USER:
            if summary.published_version is None and summary.latest_version is None:
                total -= 1
                continue
        items.append(summary)
    total_pages = (total + page_size - 1) // page_size
    return schemas.PaginatedResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.post("", response_model=schemas.Document, status_code=201)
def create_document(
    payload: schemas.DocumentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    doc = DocumentService.create_document(db, payload, current_user)
    return doc


@router.get("/{document_id}", response_model=schemas.Document)
def get_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    doc = DocumentService.get_document(db, document_id)
    visible_versions = _filter_versions_for_user(doc.versions, current_user)
    version_summaries = [
        schemas.DocumentVersionSummary.model_validate(v) for v in visible_versions
    ]
    summary = _build_document_summary(doc, current_user)
    return schemas.Document(
        **summary.model_dump(),
        versions=version_summaries,
    )


@router.patch("/{document_id}", response_model=schemas.Document)
def update_document(
    document_id: int,
    payload: schemas.DocumentUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_admin_user),
):
    return DocumentService.update_document(db, document_id, payload)


@router.delete("/{document_id}", status_code=204)
def delete_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_admin_user),
):
    DocumentService.delete_document(db, document_id)
    return None


@router.post("/{document_id}/deprecate", response_model=schemas.DocumentSummary)
def deprecate_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_admin_user),
):
    doc = DocumentService.deprecate_document(db, document_id)
    return _build_document_summary(doc, current_user)


@router.post("/{document_id}/restore", response_model=schemas.DocumentSummary)
def restore_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_admin_user),
):
    doc = DocumentService.restore_document(db, document_id)
    return _build_document_summary(doc, current_user)


@router.get("/{document_id}/versions", response_model=schemas.PaginatedResponse[schemas.DocumentVersionSummary])
def list_versions(
    document_id: int,
    status: Optional[VersionStatus] = Query(None, description="按状态筛选"),
    created_by: Optional[int] = Query(None, description="按创建人 ID 筛选"),
    published_from: Optional[datetime] = Query(None, description="发布时间起始"),
    published_to: Optional[datetime] = Query(None, description="发布时间截止"),
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(20, ge=1, le=100, description="每页数量"),
    sort_by: str = Query("version_number", description="排序字段"),
    sort_order: str = Query("desc", description="排序方向：asc 或 desc"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    versions, total = VersionService.list_versions(
        db, document_id, current_user,
        status=status,
        created_by=created_by,
        published_from=published_from,
        published_to=published_to,
        page=page,
        page_size=page_size,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    total_pages = (total + page_size - 1) // page_size
    return schemas.PaginatedResponse(
        items=versions,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.post("/{document_id}/versions", response_model=schemas.DocumentVersion, status_code=201)
def create_version(
    document_id: int,
    payload: schemas.DocumentVersionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return VersionService.create_new_version(db, document_id, payload, current_user)


@router.get("/{document_id}/versions/published", response_model=schemas.DocumentVersion)
def get_published_version(
    document_id: int,
    db: Session = Depends(get_db),
):
    return VersionService.view_published_version(db, document_id)


@router.get("/{document_id}/versions/{version_id}", response_model=schemas.DocumentVersion)
def get_version(
    document_id: int,
    version_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    version = VersionService.view_version(db, version_id, current_user)
    if version.document_id != document_id:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="该版本不属于指定文档")
    return version


@router.patch("/{document_id}/versions/{version_id}", response_model=schemas.DocumentVersion)
def edit_draft_version(
    document_id: int,
    version_id: int,
    payload: schemas.DocumentVersionUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    version = VersionService.edit_draft(db, version_id, payload, current_user)
    if version.document_id != document_id:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="该版本不属于指定文档")
    return version


@router.post(
    "/{document_id}/versions/{version_id}/submit",
    response_model=schemas.DocumentVersion,
)
def submit_for_approval(
    document_id: int,
    version_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    version = VersionService.submit_for_approval(db, version_id, current_user)
    if version.document_id != document_id:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="该版本不属于指定文档")
    return version


@router.post(
    "/{document_id}/versions/{version_id}/withdraw",
    response_model=schemas.DocumentVersion,
)
def withdraw_approval(
    document_id: int,
    version_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    version = VersionService.withdraw_approval(db, version_id, current_user)
    if version.document_id != document_id:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="该版本不属于指定文档")
    return version


@router.post(
    "/{document_id}/versions/{version_id}/rollback",
    response_model=schemas.DocumentVersion,
    status_code=201,
)
def rollback_to_version(
    document_id: int,
    version_id: int,
    payload: schemas.RollbackRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return VersionService.rollback_to_version(db, document_id, version_id, payload, current_user)


@router.get(
    "/{document_id}/versions/{version_old_id}/diff/{version_new_id}",
    response_model=schemas.VersionDiffResponse,
)
def compare_versions(
    document_id: int,
    version_old_id: int,
    version_new_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return VersionService.compare_versions(
        db, document_id, version_old_id, version_new_id, current_user
    )
