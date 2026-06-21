from datetime import datetime

from app.database import SessionLocal, Base, engine
from app.models import (
    User, UserRole, Document, DocumentVersion, VersionStatus,
    Approval, ApprovalStage, DocumentType, DocumentStatus, ApprovalFlow
)


def seed():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if db.query(User).count() > 0:
            print("数据库中已有数据，跳过种子数据初始化")
            return

        admin = User(username="admin", display_name="系统管理员", role=UserRole.ADMIN, department="行政部")
        dept_approver = User(username="dept_approver", display_name="刘部门", role=UserRole.APPROVER, department="行政部")
        final_approver = User(username="final_approver", display_name="陈制度", role=UserRole.APPROVER, department="制度管理部")
        editor = User(username="editor", display_name="李编辑", role=UserRole.USER, department="行政部")
        viewer = User(username="viewer", display_name="王查看", role=UserRole.USER, department="市场部")
        db.add_all([admin, dept_approver, final_approver, editor, viewer])
        db.flush()

        flow_regulation = ApprovalFlow(
            document_type=DocumentType.REGULATION,
            department_approver_id=dept_approver.id,
            final_approver_id=final_approver.id,
            require_department_approval=True,
            require_final_approval=True,
        )
        flow_process = ApprovalFlow(
            document_type=DocumentType.PROCESS,
            department_approver_id=dept_approver.id,
            final_approver_id=final_approver.id,
            require_department_approval=True,
            require_final_approval=False,
        )
        flow_notice = ApprovalFlow(
            document_type=DocumentType.NOTICE,
            department_approver_id=None,
            final_approver_id=final_approver.id,
            require_department_approval=False,
            require_final_approval=True,
        )
        flow_other = ApprovalFlow(
            document_type=DocumentType.OTHER,
            department_approver_id=dept_approver.id,
            final_approver_id=final_approver.id,
            require_department_approval=True,
            require_final_approval=True,
        )
        db.add_all([flow_regulation, flow_process, flow_notice, flow_other])
        db.flush()

        doc1 = Document(
            title="员工考勤管理制度",
            description="规范公司员工考勤行为，明确请假、加班等流程",
            document_type=DocumentType.REGULATION,
            status=DocumentStatus.ACTIVE,
        )
        doc2 = Document(
            title="财务报销流程说明",
            description="差旅费、办公用品采购等费用报销的标准流程",
            document_type=DocumentType.PROCESS,
            status=DocumentStatus.ACTIVE,
        )
        doc3 = Document(
            title="关于春节放假安排的通知",
            description="2024年春节放假时间安排通知",
            document_type=DocumentType.NOTICE,
            status=DocumentStatus.ACTIVE,
        )
        db.add_all([doc1, doc2, doc3])
        db.flush()

        v1_doc1 = DocumentVersion(
            document_id=doc1.id,
            version_number=1,
            content="<h1>员工考勤管理制度</h1><p>1. 工作时间：周一至周五 9:00-18:00</p><p>2. 迟到早退：每次罚款 50 元</p>",
            change_note="初始版本，包含基础考勤规则",
            status=VersionStatus.ARCHIVED,
            created_by=editor.id,
            published_at=datetime.utcnow(),
        )
        v2_doc1 = DocumentVersion(
            document_id=doc1.id,
            version_number=2,
            content="<h1>员工考勤管理制度</h1><p>1. 工作时间：周一至周五 9:00-18:00，午休 12:00-13:30</p><p>2. 弹性工作制：可在 8:00-10:00 之间到岗，满足 8 小时即可</p><p>3. 迟到早退：月累计 3 次以上书面警告</p>",
            change_note="增加弹性工作制条款，调整迟到处罚规则",
            status=VersionStatus.PUBLISHED,
            created_by=editor.id,
            parent_version_id=v1_doc1.id,
            published_at=datetime.utcnow(),
        )
        v3_doc1 = DocumentVersion(
            document_id=doc1.id,
            version_number=3,
            content="<h1>员工考勤管理制度</h1><p>1. 工作时间：周一至周五 9:00-18:00，午休 12:00-13:30</p><p>2. 弹性工作制：可在 8:00-10:00 之间到岗，满足 8 小时即可</p><p>3. 远程办公：每周可申请 1 天远程办公</p><p>4. 迟到早退：月累计 3 次以上书面警告</p>",
            change_note="新增远程办公条款（待部门审批）",
            status=VersionStatus.PENDING_DEPT_APPROVAL,
            current_approval_stage=ApprovalStage.DEPARTMENT,
            created_by=editor.id,
            parent_version_id=v2_doc1.id,
        )
        v4_doc1 = DocumentVersion(
            document_id=doc1.id,
            version_number=4,
            content="<h1>员工考勤管理制度</h1><p>草稿：增加年假调整内容...</p>",
            change_note="草拟新的年假方案",
            status=VersionStatus.DRAFT,
            created_by=editor.id,
            parent_version_id=v2_doc1.id,
        )
        db.add_all([v1_doc1, v2_doc1, v3_doc1, v4_doc1])
        db.flush()

        dept_approval_v2 = Approval(
            version_id=v2_doc1.id,
            approver_id=dept_approver.id,
            stage=ApprovalStage.DEPARTMENT,
            comment="部门审核通过，建议提交终审",
            approved=True,
            created_at=datetime.utcnow(),
        )
        final_approval_v2 = Approval(
            version_id=v2_doc1.id,
            approver_id=final_approver.id,
            stage=ApprovalStage.FINAL,
            comment="弹性工作制方案合理，同意发布",
            approved=True,
            created_at=datetime.utcnow(),
        )
        db.add_all([dept_approval_v2, final_approval_v2])

        v1_doc2 = DocumentVersion(
            document_id=doc2.id,
            version_number=1,
            content="<h1>财务报销流程说明</h1><p>1. 差旅费：需提前申请，凭发票实报实销</p><p>2. 办公用品：统一由行政部采购</p>",
            change_note="初始版本",
            status=VersionStatus.REJECTED,
            created_by=editor.id,
        )
        v2_doc2 = DocumentVersion(
            document_id=doc2.id,
            version_number=2,
            content="<h1>财务报销流程说明</h1><p>1. 差旅费住宿标准：一线城市 500 元/天，其他城市 300 元/天</p><p>2. 交通费：凭票据实报销</p>",
            change_note="根据审批意见补充住宿标准",
            status=VersionStatus.DRAFT,
            created_by=editor.id,
            parent_version_id=v1_doc2.id,
        )
        db.add_all([v1_doc2, v2_doc2])
        db.flush()

        rej_doc2 = Approval(
            version_id=v1_doc2.id,
            approver_id=dept_approver.id,
            stage=ApprovalStage.DEPARTMENT,
            comment="缺少具体住宿标准和交通限额，需补充后重新提交",
            approved=False,
            created_at=datetime.utcnow(),
        )
        db.add(rej_doc2)

        v1_doc3 = DocumentVersion(
            document_id=doc3.id,
            version_number=1,
            content="<h1>关于春节放假安排的通知</h1><p>2024年春节放假时间：2月9日至2月17日，共9天</p>",
            change_note="初始版本",
            status=VersionStatus.PUBLISHED,
            created_by=editor.id,
            published_at=datetime.utcnow(),
        )
        db.add(v1_doc3)
        db.flush()

        notice_approval = Approval(
            version_id=v1_doc3.id,
            approver_id=final_approver.id,
            stage=ApprovalStage.FINAL,
            comment="通知内容准确，同意发布",
            approved=True,
            created_at=datetime.utcnow(),
        )
        db.add(notice_approval)

        db.commit()
        print("演示数据初始化完成！")
        print("可用用户 ID（请求头 X-User-Id）：")
        print("  1 - admin (系统管理员)")
        print("  2 - dept_approver (刘部门，部门审批人)")
        print("  3 - final_approver (陈制度，终审/制度管理员)")
        print("  4 - editor (李编辑，普通用户)")
        print("  5 - viewer (王查看，普通用户)")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
