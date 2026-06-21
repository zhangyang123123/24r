import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models import (
    User, UserRole, Document, DocumentVersion, VersionStatus,
    DocumentStatus, DocumentType, ApprovalStage, ApprovalFlow, Approval
)

SQLALCHEMY_DATABASE_URL = "sqlite://"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base.metadata.create_all(bind=engine)


def override_get_db():
    try:
        db = TestingSessionLocal()
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(scope="function")
def db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(scope="function")
def client():
    return TestClient(app)


@pytest.fixture(scope="function")
def test_users(db):
    admin = User(
        username="admin", display_name="系统管理员",
        role=UserRole.ADMIN, department="行政部"
    )
    dept_approver = User(
        username="dept_approver", display_name="刘部门",
        role=UserRole.APPROVER, department="行政部"
    )
    final_approver = User(
        username="final_approver", display_name="陈制度",
        role=UserRole.APPROVER, department="制度管理部"
    )
    editor = User(
        username="editor", display_name="李编辑",
        role=UserRole.USER, department="行政部"
    )
    viewer = User(
        username="viewer", display_name="王查看",
        role=UserRole.USER, department="市场部"
    )
    db.add_all([admin, dept_approver, final_approver, editor, viewer])
    db.commit()
    db.refresh(admin)
    db.refresh(dept_approver)
    db.refresh(final_approver)
    db.refresh(editor)
    db.refresh(viewer)

    flow = ApprovalFlow(
        document_type=DocumentType.REGULATION,
        department_approver_id=dept_approver.id,
        final_approver_id=final_approver.id,
        require_department_approval=True,
        require_final_approval=True,
    )
    db.add(flow)
    db.commit()

    return {
        "admin": admin,
        "dept_approver": dept_approver,
        "final_approver": final_approver,
        "editor": editor,
        "viewer": viewer,
    }


def auth_headers(user):
    return {"X-User-Id": str(user.id)}
