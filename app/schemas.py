from datetime import datetime
from typing import Optional, List, Generic, TypeVar

from pydantic import BaseModel, Field

from app.models import VersionStatus, UserRole, DocumentStatus, ApprovalStage, DocumentType

T = TypeVar("T")


class PaginatedResponse(BaseModel, Generic[T]):
    items: List[T]
    total: int
    page: int
    page_size: int
    total_pages: int


class UserBase(BaseModel):
    username: str
    display_name: str
    role: UserRole = UserRole.USER
    department: Optional[str] = None


class UserCreate(UserBase):
    pass


class User(UserBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True


class ApprovalBase(BaseModel):
    comment: Optional[str] = None
    approved: bool


class ApprovalCreate(ApprovalBase):
    pass


class Approval(ApprovalBase):
    id: int
    version_id: int
    approver_id: int
    approver: User
    stage: ApprovalStage
    created_at: datetime

    class Config:
        from_attributes = True


class DocumentVersionBase(BaseModel):
    content: str
    change_note: Optional[str] = None


class DocumentVersionCreate(DocumentVersionBase):
    pass


class DocumentVersionUpdate(BaseModel):
    content: Optional[str] = None
    change_note: Optional[str] = None


class DocumentVersionSummary(BaseModel):
    id: int
    version_number: int
    status: VersionStatus
    current_approval_stage: Optional[ApprovalStage] = None
    change_note: Optional[str] = None
    created_by: int
    creator: User
    created_at: datetime
    published_at: Optional[datetime] = None
    scheduled_publish_at: Optional[datetime] = None
    parent_version_id: Optional[int] = None

    class Config:
        from_attributes = True


class DocumentVersion(DocumentVersionSummary):
    content: str
    approvals: List[Approval] = []

    class Config:
        from_attributes = True


class DocumentBase(BaseModel):
    title: str
    description: Optional[str] = None
    document_type: DocumentType = DocumentType.OTHER


class DocumentCreate(DocumentBase):
    content: str = ""
    change_note: Optional[str] = "初始版本"


class DocumentUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    document_type: Optional[DocumentType] = None


class DocumentSummary(BaseModel):
    id: int
    title: str
    description: Optional[str] = None
    document_type: DocumentType
    status: DocumentStatus
    created_at: datetime
    updated_at: datetime
    published_version: Optional[DocumentVersionSummary] = None
    latest_version: Optional[DocumentVersionSummary] = None

    class Config:
        from_attributes = True


class Document(DocumentSummary):
    versions: List[DocumentVersionSummary] = []

    class Config:
        from_attributes = True


class SubmitApprovalRequest(BaseModel):
    pass


class ApprovalRequest(BaseModel):
    approved: bool
    comment: Optional[str] = None


class RollbackRequest(BaseModel):
    change_note: Optional[str] = None


class ApprovalFlowBase(BaseModel):
    document_type: DocumentType
    department_approver_id: Optional[int] = None
    final_approver_id: Optional[int] = None
    require_department_approval: bool = True
    require_final_approval: bool = True


class ApprovalFlowCreate(ApprovalFlowBase):
    pass


class ApprovalFlowUpdate(BaseModel):
    department_approver_id: Optional[int] = None
    final_approver_id: Optional[int] = None
    require_department_approval: Optional[bool] = None
    require_final_approval: Optional[bool] = None


class ApprovalFlow(ApprovalFlowBase):
    id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class PublishRequest(BaseModel):
    scheduled_publish_at: Optional[datetime] = None


class DiffLine(BaseModel):
    type: str
    content: str
    line_number_old: Optional[int] = None
    line_number_new: Optional[int] = None


class VersionDiffResponse(BaseModel):
    version_old_id: int
    version_new_id: int
    content_diff: List[DiffLine]
    change_note_diff: List[DiffLine]
    change_note_old: Optional[str] = None
    change_note_new: Optional[str] = None
