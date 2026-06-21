import difflib
from datetime import datetime
from typing import List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_

from app import models, schemas
from app.models import (
    Document, DocumentVersion, User, Approval, VersionStatus,
    DocumentStatus, ApprovalStage, DocumentType, ApprovalFlow
)


class DocumentService:
    @staticmethod
    def list_documents(
        db: Session,
        current_user: User,
        include_all: bool = False,
        title: Optional[str] = None,
        created_by: Optional[int] = None,
        status: Optional[DocumentStatus] = None,
        document_type: Optional[DocumentType] = None,
        page: int = 1,
        page_size: int = 20,
        sort_by: str = "updated_at",
        sort_order: str = "desc",
    ) -> Tuple[List[Document], int]:
        query = db.query(Document)

        if title:
            query = query.filter(Document.title.ilike(f"%{title}%"))

        if created_by:
            query = query.join(DocumentVersion).filter(DocumentVersion.created_by == created_by)

        if document_type:
            query = query.filter(Document.document_type == document_type)

        if status is not None:
            query = query.filter(Document.status == status)
        elif not include_all:
            query = query.filter(Document.status == DocumentStatus.ACTIVE)

        valid_sort_columns = ["id", "title", "created_at", "updated_at"]
        if sort_by not in valid_sort_columns:
            raise HTTPException(status_code=400, detail=f"无效的排序字段: {sort_by}")
        if sort_order not in ["asc", "desc"]:
            raise HTTPException(status_code=400, detail=f"无效的排序方向: {sort_order}")

        sort_column = getattr(Document, sort_by)
        if sort_order == "desc":
            query = query.order_by(sort_column.desc())
        else:
            query = query.order_by(sort_column.asc())

        total = query.count()
        offset = (page - 1) * page_size
        docs = query.offset(offset).limit(page_size).all()
        return docs, total

    @staticmethod
    def get_document(db: Session, document_id: int) -> Document:
        doc = db.query(Document).filter(Document.id == document_id).first()
        if not doc:
            raise HTTPException(status_code=404, detail="文档不存在")
        return doc

    @staticmethod
    def create_document(
        db: Session,
        payload: schemas.DocumentCreate,
        current_user: User,
    ) -> Document:
        doc = Document(
            title=payload.title,
            description=payload.description,
            document_type=payload.document_type,
        )
        db.add(doc)
        db.flush()

        version = DocumentVersion(
            document_id=doc.id,
            version_number=1,
            content=payload.content,
            change_note=payload.change_note,
            status=VersionStatus.DRAFT,
            created_by=current_user.id,
            parent_version_id=None,
        )
        db.add(version)
        db.commit()
        db.refresh(doc)
        return doc

    @staticmethod
    def update_document(
        db: Session,
        document_id: int,
        payload: schemas.DocumentUpdate,
    ) -> Document:
        doc = DocumentService.get_document(db, document_id)
        update_data = payload.model_dump(exclude_unset=True)
        for key, value in update_data.items():
            setattr(doc, key, value)
        db.commit()
        db.refresh(doc)
        return doc

    @staticmethod
    def delete_document(db: Session, document_id: int) -> None:
        doc = DocumentService.get_document(db, document_id)
        db.delete(doc)
        db.commit()

    @staticmethod
    def deprecate_document(db: Session, document_id: int) -> Document:
        doc = DocumentService.get_document(db, document_id)
        if doc.status == DocumentStatus.DEPRECATED:
            raise HTTPException(status_code=400, detail="文档已处于作废状态")
        doc.status = DocumentStatus.DEPRECATED
        db.commit()
        db.refresh(doc)
        return doc

    @staticmethod
    def restore_document(db: Session, document_id: int) -> Document:
        doc = DocumentService.get_document(db, document_id)
        if doc.status == DocumentStatus.ACTIVE:
            raise HTTPException(status_code=400, detail="文档已处于启用状态")
        doc.status = DocumentStatus.ACTIVE
        db.commit()
        db.refresh(doc)
        return doc


class VersionService:
    @staticmethod
    def get_version(db: Session, version_id: int) -> DocumentVersion:
        v = db.query(DocumentVersion).filter(DocumentVersion.id == version_id).first()
        if not v:
            raise HTTPException(status_code=404, detail="版本不存在")
        return v

    @staticmethod
    def _ensure_can_view_version(version: DocumentVersion, current_user: User) -> None:
        if version.status in (VersionStatus.PUBLISHED, VersionStatus.ARCHIVED):
            return
        if current_user.role in (models.UserRole.APPROVER, models.UserRole.ADMIN):
            return
        if version.created_by == current_user.id:
            return
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权查看该版本内容（仅作者、审批人、管理员可查看草稿或审批中的版本）",
        )

    @staticmethod
    def view_version(db: Session, version_id: int, current_user: User) -> DocumentVersion:
        version = VersionService.get_version(db, version_id)
        VersionService._ensure_can_view_version(version, current_user)
        return version

    @staticmethod
    def view_published_version(db: Session, document_id: int) -> DocumentVersion:
        version = (
            db.query(DocumentVersion)
            .filter(
                DocumentVersion.document_id == document_id,
                DocumentVersion.status == VersionStatus.PUBLISHED,
            )
            .order_by(DocumentVersion.version_number.desc())
            .first()
        )
        if not version:
            raise HTTPException(status_code=404, detail="该文档暂无已发布版本")
        return version

    @staticmethod
    def list_versions(
        db: Session,
        document_id: int,
        current_user: User,
        status: Optional[VersionStatus] = None,
        created_by: Optional[int] = None,
        published_from: Optional[datetime] = None,
        published_to: Optional[datetime] = None,
        page: int = 1,
        page_size: int = 20,
        sort_by: str = "version_number",
        sort_order: str = "desc",
    ) -> Tuple[List[DocumentVersion], int]:
        DocumentService.get_document(db, document_id)
        query = db.query(DocumentVersion).filter(DocumentVersion.document_id == document_id)

        if current_user.role == models.UserRole.USER:
            allowed_statuses = (VersionStatus.PUBLISHED, VersionStatus.ARCHIVED)
            query = query.filter(
                or_(
                    DocumentVersion.status.in_(allowed_statuses),
                    DocumentVersion.created_by == current_user.id,
                )
            )

        if status:
            query = query.filter(DocumentVersion.status == status)

        if created_by:
            query = query.filter(DocumentVersion.created_by == created_by)

        if published_from:
            query = query.filter(DocumentVersion.published_at >= published_from)

        if published_to:
            query = query.filter(DocumentVersion.published_at <= published_to)

        valid_sort_columns = ["id", "version_number", "status", "created_at", "published_at"]
        if sort_by not in valid_sort_columns:
            raise HTTPException(status_code=400, detail=f"无效的排序字段: {sort_by}")
        if sort_order not in ["asc", "desc"]:
            raise HTTPException(status_code=400, detail=f"无效的排序方向: {sort_order}")

        sort_column = getattr(DocumentVersion, sort_by)
        if sort_order == "desc":
            query = query.order_by(sort_column.desc())
        else:
            query = query.order_by(sort_column.asc())

        total = query.count()
        offset = (page - 1) * page_size
        versions = query.offset(offset).limit(page_size).all()
        return versions, total

    @staticmethod
    def _next_version_number(db: Session, document_id: int) -> int:
        max_v = (
            db.query(DocumentVersion)
            .filter(DocumentVersion.document_id == document_id)
            .with_entities(DocumentVersion.version_number)
            .order_by(DocumentVersion.version_number.desc())
            .first()
        )
        return (max_v[0] if max_v else 0) + 1

    @staticmethod
    def create_new_version(
        db: Session,
        document_id: int,
        payload: schemas.DocumentVersionCreate,
        current_user: User,
        parent_version_id: Optional[int] = None,
    ) -> DocumentVersion:
        doc = DocumentService.get_document(db, document_id)

        if doc.status != DocumentStatus.ACTIVE:
            raise HTTPException(
                status_code=400,
                detail=f"文档状态为 {doc.status.value}，仅活动文档可创建新版本",
            )

        if parent_version_id:
            parent = VersionService.get_version(db, parent_version_id)
            if parent.document_id != document_id:
                raise HTTPException(status_code=400, detail="父版本不属于该文档")
            if parent.status in (VersionStatus.PENDING_DEPT_APPROVAL, VersionStatus.PENDING_FINAL_APPROVAL):
                raise HTTPException(
                    status_code=400,
                    detail=f"父版本状态为 {parent.status.value}，不能基于审批中版本创建新版本",
                )

        new_version = DocumentVersion(
            document_id=document_id,
            version_number=VersionService._next_version_number(db, document_id),
            content=payload.content,
            change_note=payload.change_note,
            status=VersionStatus.DRAFT,
            created_by=current_user.id,
            parent_version_id=parent_version_id,
        )
        db.add(new_version)
        db.commit()
        db.refresh(new_version)
        return new_version

    @staticmethod
    def edit_draft(
        db: Session,
        version_id: int,
        payload: schemas.DocumentVersionUpdate,
        current_user: User,
    ) -> DocumentVersion:
        version = VersionService.get_version(db, version_id)
        if version.status != VersionStatus.DRAFT:
            raise HTTPException(status_code=400, detail="只能编辑草稿状态的版本")
        if version.created_by != current_user.id and current_user.role != models.UserRole.ADMIN:
            raise HTTPException(status_code=403, detail="只能编辑自己创建的草稿")

        update_data = payload.model_dump(exclude_unset=True)
        for key, value in update_data.items():
            setattr(version, key, value)
        db.commit()
        db.refresh(version)
        return version

    @staticmethod
    def rollback_to_version(
        db: Session,
        document_id: int,
        target_version_id: int,
        payload: schemas.RollbackRequest,
        current_user: User,
    ) -> DocumentVersion:
        target = VersionService.get_version(db, target_version_id)
        if target.document_id != document_id:
            raise HTTPException(status_code=400, detail="目标版本不属于该文档")

        rollback_note = payload.change_note or f"回滚至 v{target.version_number}"
        full_note = f"{rollback_note}（基于版本 v{target.version_number}）"

        return VersionService.create_new_version(
            db=db,
            document_id=document_id,
            payload=schemas.DocumentVersionCreate(
                content=target.content,
                change_note=full_note,
            ),
            current_user=current_user,
            parent_version_id=target.id,
        )

    @staticmethod
    def submit_for_approval(
        db: Session,
        version_id: int,
        current_user: User,
    ) -> DocumentVersion:
        version = VersionService.get_version(db, version_id)

        if version.document.status != DocumentStatus.ACTIVE:
            raise HTTPException(
                status_code=400,
                detail=f"文档状态为 {version.document.status.value}，仅活动文档可提交审批",
            )

        if version.status != VersionStatus.DRAFT:
            raise HTTPException(
                status_code=400,
                detail=f"当前状态为 {version.status.value}，仅草稿可提交审批",
            )

        if version.created_by != current_user.id and current_user.role != models.UserRole.ADMIN:
            raise HTTPException(status_code=403, detail="只能提交自己创建的草稿")

        flow = ApprovalFlowService.get_flow_by_type(db, version.document.document_type)

        if flow.require_department_approval and not flow.department_approver_id:
            raise HTTPException(
                status_code=400,
                detail=f"文档类型 {version.document.document_type.value} 未配置部门审批人，无法提交",
            )
        if flow.require_final_approval and not flow.final_approver_id:
            raise HTTPException(
                status_code=400,
                detail=f"文档类型 {version.document.document_type.value} 未配置终审人，无法提交",
            )

        if flow.require_department_approval:
            version.status = VersionStatus.PENDING_DEPT_APPROVAL
            version.current_approval_stage = ApprovalStage.DEPARTMENT
        elif flow.require_final_approval:
            version.status = VersionStatus.PENDING_FINAL_APPROVAL
            version.current_approval_stage = ApprovalStage.FINAL
        else:
            version.status = VersionStatus.APPROVED
            version.current_approval_stage = None

        db.commit()
        db.refresh(version)
        return version

    @staticmethod
    def withdraw_approval(
        db: Session,
        version_id: int,
        current_user: User,
    ) -> DocumentVersion:
        version = VersionService.get_version(db, version_id)

        if version.document.status != DocumentStatus.ACTIVE:
            raise HTTPException(
                status_code=400,
                detail=f"文档状态为 {version.document.status.value}，仅活动文档可撤回审批",
            )

        if version.status not in (VersionStatus.PENDING_DEPT_APPROVAL, VersionStatus.PENDING_FINAL_APPROVAL):
            raise HTTPException(
                status_code=400,
                detail=f"当前状态为 {version.status.value}，仅审批中版本可撤回",
            )

        if version.created_by != current_user.id and current_user.role != models.UserRole.ADMIN:
            raise HTTPException(status_code=403, detail="只能撤回自己提交的审批")

        current_stage = version.current_approval_stage
        existing_approvals = (
            db.query(Approval)
            .filter(
                Approval.version_id == version_id,
                Approval.stage == current_stage,
            )
            .count()
        )
        if existing_approvals > 0:
            raise HTTPException(
                status_code=400,
                detail="当前审批阶段已有人处理，无法撤回",
            )

        version.status = VersionStatus.DRAFT
        version.current_approval_stage = None
        db.commit()
        db.refresh(version)
        return version

    @staticmethod
    def list_pending_approvals(db: Session, current_user: User) -> List[DocumentVersion]:
        pending_statuses = [
            VersionStatus.PENDING_DEPT_APPROVAL,
            VersionStatus.PENDING_FINAL_APPROVAL,
        ]

        if current_user.role == models.UserRole.ADMIN:
            return (
                db.query(DocumentVersion)
                .filter(
                    DocumentVersion.status.in_(pending_statuses),
                    Document.status == DocumentStatus.ACTIVE,
                )
                .join(Document)
                .order_by(DocumentVersion.created_at.asc())
                .all()
            )

        dept_flows = (
            db.query(ApprovalFlow)
            .filter(ApprovalFlow.department_approver_id == current_user.id)
            .all()
        )
        dept_types = [f.document_type for f in dept_flows]

        final_flows = (
            db.query(ApprovalFlow)
            .filter(ApprovalFlow.final_approver_id == current_user.id)
            .all()
        )
        final_types = [f.document_type for f in final_flows]

        if not dept_types and not final_types:
            return []

        conditions = []
        if dept_types:
            conditions.append(
                and_(
                    DocumentVersion.status == VersionStatus.PENDING_DEPT_APPROVAL,
                    Document.document_type.in_(dept_types),
                )
            )
        if final_types:
            conditions.append(
                and_(
                    DocumentVersion.status == VersionStatus.PENDING_FINAL_APPROVAL,
                    Document.document_type.in_(final_types),
                )
            )

        return (
            db.query(DocumentVersion)
            .join(Document)
            .filter(
                DocumentVersion.status.in_(pending_statuses),
                Document.status == DocumentStatus.ACTIVE,
                or_(*conditions),
            )
            .order_by(DocumentVersion.created_at.asc())
            .all()
        )

    @staticmethod
    def _compute_diff(old_text: str, new_text: str) -> List[schemas.DiffLine]:
        old_lines = old_text.splitlines(keepends=True) if old_text else []
        new_lines = new_text.splitlines(keepends=True) if new_text else []

        diff = list(difflib.unified_diff(
            old_lines, new_lines,
            fromfile='old', tofile='new',
            lineterm=''
        ))

        result = []
        old_line_num = 0
        new_line_num = 0
        in_header = True

        for line in diff:
            if line.startswith('---') or line.startswith('+++'):
                continue
            if line.startswith('@@'):
                in_header = False
                import re
                match = re.match(r'@@ -(\d+),?\d* \+(\d+),?\d* @@', line)
                if match:
                    old_line_num = int(match.group(1)) - 1
                    new_line_num = int(match.group(2)) - 1
                continue

            if line.startswith('-'):
                old_line_num += 1
                result.append(schemas.DiffLine(
                    type='removed',
                    content=line[1:],
                    line_number_old=old_line_num,
                ))
            elif line.startswith('+'):
                new_line_num += 1
                result.append(schemas.DiffLine(
                    type='added',
                    content=line[1:],
                    line_number_new=new_line_num,
                ))
            else:
                old_line_num += 1
                new_line_num += 1
                result.append(schemas.DiffLine(
                    type='unchanged',
                    content=line[1:],
                    line_number_old=old_line_num,
                    line_number_new=new_line_num,
                ))

        return result

    @staticmethod
    def compare_versions(
        db: Session,
        document_id: int,
        version_old_id: int,
        version_new_id: int,
        current_user: User,
    ) -> schemas.VersionDiffResponse:
        v_old = VersionService.view_version(db, version_old_id, current_user)
        v_new = VersionService.view_version(db, version_new_id, current_user)

        if v_old.document_id != document_id or v_new.document_id != document_id:
            raise HTTPException(status_code=400, detail="两个版本必须属于同一文档")

        content_diff = VersionService._compute_diff(v_old.content, v_new.content)
        change_note_diff = VersionService._compute_diff(
            v_old.change_note or "", v_new.change_note or ""
        )

        return schemas.VersionDiffResponse(
            version_old_id=version_old_id,
            version_new_id=version_new_id,
            content_diff=content_diff,
            change_note_diff=change_note_diff,
            change_note_old=v_old.change_note,
            change_note_new=v_new.change_note,
        )

    @staticmethod
    def publish_version(
        db: Session,
        version_id: int,
        current_user: User,
        scheduled_publish_at: Optional[datetime] = None,
    ) -> DocumentVersion:
        version = VersionService.get_version(db, version_id)
        if version.status == VersionStatus.PUBLISHED:
            if scheduled_publish_at is None:
                raise HTTPException(
                    status_code=400,
                    detail="该版本已发布，无需重复发布",
                )

        if version.status not in (VersionStatus.APPROVED, VersionStatus.PUBLISHED):
            raise HTTPException(
                status_code=400,
                detail=f"当前状态为 {version.status.value}，仅已通过全部审批的版本可发布",
            )

        flow = ApprovalFlowService.get_flow_by_type(db, version.document.document_type)
        is_approver = (
            current_user.role == models.UserRole.ADMIN
            or flow.final_approver_id == current_user.id
        )
        if not is_approver:
            raise HTTPException(
                status_code=403,
                detail="仅终审人或管理员可执行发布操作",
            )

        if scheduled_publish_at and scheduled_publish_at <= datetime.utcnow():
            raise HTTPException(status_code=400, detail="定时发布时间必须晚于当前时间")

        if scheduled_publish_at:
            version.scheduled_publish_at = scheduled_publish_at
            version.status = VersionStatus.APPROVED
        else:
            VersionService._do_publish(db, version)

        db.commit()
        db.refresh(version)
        return version

    @staticmethod
    def _do_publish(db: Session, version: DocumentVersion) -> None:
        version.status = VersionStatus.PUBLISHED
        version.published_at = datetime.utcnow()
        version.scheduled_publish_at = None

        prev_published = (
            db.query(DocumentVersion)
            .filter(
                DocumentVersion.document_id == version.document_id,
                DocumentVersion.status == VersionStatus.PUBLISHED,
            )
            .all()
        )
        for pv in prev_published:
            pv.status = VersionStatus.ARCHIVED

    @staticmethod
    def execute_scheduled_publishes(db: Session) -> int:
        now = datetime.utcnow()
        scheduled = (
            db.query(DocumentVersion)
            .filter(
                DocumentVersion.status == VersionStatus.APPROVED,
                DocumentVersion.scheduled_publish_at.isnot(None),
                DocumentVersion.scheduled_publish_at <= now,
            )
            .all()
        )

        count = 0
        for version in scheduled:
            VersionService._do_publish(db, version)
            count += 1

        if count > 0:
            db.commit()

        return count


class ApprovalService:
    @staticmethod
    def _can_approve_stage(db: Session, version: DocumentVersion, approver: User, stage: ApprovalStage) -> bool:
        flow = ApprovalFlowService.get_flow_by_type(db, version.document.document_type)

        if stage == ApprovalStage.DEPARTMENT:
            return (
                approver.role == models.UserRole.ADMIN
                or flow.department_approver_id == approver.id
            )
        elif stage == ApprovalStage.FINAL:
            return (
                approver.role == models.UserRole.ADMIN
                or flow.final_approver_id == approver.id
            )
        return False

    @staticmethod
    def approve_version(
        db: Session,
        version_id: int,
        payload: schemas.ApprovalRequest,
        approver: User,
    ) -> DocumentVersion:
        version = VersionService.get_version(db, version_id)

        if version.document.status != DocumentStatus.ACTIVE:
            raise HTTPException(
                status_code=400,
                detail=f"文档状态为 {version.document.status.value}，仅活动文档可审批",
            )

        if version.status not in (VersionStatus.PENDING_DEPT_APPROVAL, VersionStatus.PENDING_FINAL_APPROVAL):
            raise HTTPException(
                status_code=400,
                detail=f"当前状态为 {version.status.value}，仅审批中版本可处理",
            )

        current_stage = version.current_approval_stage
        if not current_stage:
            raise HTTPException(
                status_code=400,
                detail="版本状态异常：审批中版本未设置审批阶段",
            )

        expected_status = (
            VersionStatus.PENDING_DEPT_APPROVAL
            if current_stage == ApprovalStage.DEPARTMENT
            else VersionStatus.PENDING_FINAL_APPROVAL
        )
        if version.status != expected_status:
            raise HTTPException(
                status_code=400,
                detail=f"版本状态与审批阶段不一致：状态 {version.status.value}，阶段 {current_stage.value}",
            )

        flow = ApprovalFlowService.get_flow_by_type(db, version.document.document_type)
        if current_stage == ApprovalStage.DEPARTMENT and not flow.require_department_approval:
            raise HTTPException(
                status_code=400,
                detail=f"该文档类型不需要部门审批，当前审批阶段异常",
            )
        if current_stage == ApprovalStage.FINAL and not flow.require_final_approval:
            raise HTTPException(
                status_code=400,
                detail=f"该文档类型不需要终审，当前审批阶段异常",
            )

        if not ApprovalService._can_approve_stage(db, version, approver, current_stage):
            raise HTTPException(
                status_code=403,
                detail="您不是当前审批阶段的负责人，无权审批",
            )

        existing = (
            db.query(Approval)
            .filter(
                Approval.version_id == version_id,
                Approval.stage == current_stage,
            )
            .first()
        )
        if existing:
            raise HTTPException(status_code=400, detail="该阶段已完成审批")

        approval = Approval(
            version_id=version_id,
            approver_id=approver.id,
            stage=current_stage,
            comment=payload.comment,
            approved=payload.approved,
        )
        db.add(approval)

        if not payload.approved:
            version.status = VersionStatus.REJECTED
            version.current_approval_stage = None
            db.commit()
            db.refresh(version)
            return version

        if current_stage == ApprovalStage.DEPARTMENT:
            if flow.require_final_approval:
                if not flow.final_approver_id:
                    raise HTTPException(
                        status_code=400,
                        detail="未配置终审人，无法进入终审阶段",
                    )
                version.status = VersionStatus.PENDING_FINAL_APPROVAL
                version.current_approval_stage = ApprovalStage.FINAL
            else:
                version.status = VersionStatus.APPROVED
                version.current_approval_stage = None
        elif current_stage == ApprovalStage.FINAL:
            version.status = VersionStatus.APPROVED
            version.current_approval_stage = None

        db.commit()
        db.refresh(version)
        return version


class ApprovalFlowService:
    @staticmethod
    def get_flow_by_type(db: Session, document_type: DocumentType) -> ApprovalFlow:
        flow = db.query(ApprovalFlow).filter(ApprovalFlow.document_type == document_type).first()
        if not flow:
            default_approver = (
                db.query(User)
                .filter(User.role == models.UserRole.APPROVER)
                .first()
            )
            flow = ApprovalFlow(
                document_type=document_type,
                department_approver_id=default_approver.id if default_approver else None,
                final_approver_id=default_approver.id if default_approver else None,
                require_department_approval=True,
                require_final_approval=True,
            )
            db.add(flow)
            db.commit()
            db.refresh(flow)
        return flow

    @staticmethod
    def list_flows(db: Session) -> List[ApprovalFlow]:
        return db.query(ApprovalFlow).order_by(ApprovalFlow.id.asc()).all()

    @staticmethod
    def create_flow(db: Session, payload: schemas.ApprovalFlowCreate) -> ApprovalFlow:
        existing = db.query(ApprovalFlow).filter(ApprovalFlow.document_type == payload.document_type).first()
        if existing:
            raise HTTPException(status_code=400, detail="该文档类型的审批流已存在")
        flow = ApprovalFlow(**payload.model_dump())
        db.add(flow)
        db.commit()
        db.refresh(flow)
        return flow

    @staticmethod
    def update_flow(db: Session, flow_id: int, payload: schemas.ApprovalFlowUpdate) -> ApprovalFlow:
        flow = db.query(ApprovalFlow).filter(ApprovalFlow.id == flow_id).first()
        if not flow:
            raise HTTPException(status_code=404, detail="审批流不存在")
        update_data = payload.model_dump(exclude_unset=True)
        for key, value in update_data.items():
            setattr(flow, key, value)
        db.commit()
        db.refresh(flow)
        return flow

    @staticmethod
    def delete_flow(db: Session, flow_id: int) -> None:
        flow = db.query(ApprovalFlow).filter(ApprovalFlow.id == flow_id).first()
        if not flow:
            raise HTTPException(status_code=404, detail="审批流不存在")
        db.delete(flow)
        db.commit()
