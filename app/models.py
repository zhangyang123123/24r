import enum
from datetime import datetime

from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, Enum, Boolean
from sqlalchemy.orm import relationship

from app.database import Base


class VersionStatus(str, enum.Enum):
    DRAFT = "draft"
    PENDING_DEPT_APPROVAL = "pending_dept_approval"
    PENDING_FINAL_APPROVAL = "pending_final_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class ApprovalStage(str, enum.Enum):
    DEPARTMENT = "department"
    FINAL = "final"


class DocumentType(str, enum.Enum):
    REGULATION = "regulation"
    PROCESS = "process"
    NOTICE = "notice"
    OTHER = "other"


class UserRole(str, enum.Enum):
    USER = "user"
    APPROVER = "approver"
    ADMIN = "admin"


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    display_name = Column(String(100), nullable=False)
    role = Column(Enum(UserRole), default=UserRole.USER, nullable=False)
    department = Column(String(100), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    created_versions = relationship(
        "DocumentVersion", back_populates="creator", foreign_keys="DocumentVersion.created_by"
    )
    approvals = relationship("Approval", back_populates="approver")


class DocumentStatus(str, enum.Enum):
    ACTIVE = "active"
    DEPRECATED = "deprecated"


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False, index=True)
    description = Column(Text, nullable=True)
    document_type = Column(Enum(DocumentType), default=DocumentType.OTHER, nullable=False, index=True)
    status = Column(Enum(DocumentStatus), default=DocumentStatus.ACTIVE, nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    versions = relationship(
        "DocumentVersion", back_populates="document", cascade="all, delete-orphan", order_by="DocumentVersion.version_number.desc()"
    )
    published_version = relationship(
        "DocumentVersion",
        primaryjoin="and_(Document.id==DocumentVersion.document_id, DocumentVersion.status=='published')",
        uselist=False,
        viewonly=True,
    )


class DocumentVersion(Base):
    __tablename__ = "document_versions"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=False, index=True)
    version_number = Column(Integer, nullable=False)
    content = Column(Text, nullable=False)
    change_note = Column(Text, nullable=True)
    status = Column(Enum(VersionStatus), default=VersionStatus.DRAFT, nullable=False, index=True)
    current_approval_stage = Column(Enum(ApprovalStage), nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    published_at = Column(DateTime, nullable=True)
    scheduled_publish_at = Column(DateTime, nullable=True)
    parent_version_id = Column(Integer, ForeignKey("document_versions.id"), nullable=True)

    document = relationship("Document", back_populates="versions")
    creator = relationship("User", back_populates="created_versions", foreign_keys=[created_by])
    parent_version = relationship("DocumentVersion", remote_side=[id], backref="child_versions")
    approvals = relationship("Approval", back_populates="version", cascade="all, delete-orphan")


class Approval(Base):
    __tablename__ = "approvals"

    id = Column(Integer, primary_key=True, index=True)
    version_id = Column(Integer, ForeignKey("document_versions.id"), nullable=False, index=True)
    approver_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    stage = Column(Enum(ApprovalStage), nullable=False)
    comment = Column(Text, nullable=True)
    approved = Column(Boolean, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    version = relationship("DocumentVersion", back_populates="approvals")
    approver = relationship("User", back_populates="approvals")


class ApprovalFlow(Base):
    __tablename__ = "approval_flows"

    id = Column(Integer, primary_key=True, index=True)
    document_type = Column(Enum(DocumentType), unique=True, nullable=False, index=True)
    department_approver_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    final_approver_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    require_department_approval = Column(Boolean, default=True, nullable=False)
    require_final_approval = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    department_approver = relationship("User", foreign_keys=[department_approver_id])
    final_approver = relationship("User", foreign_keys=[final_approver_id])
