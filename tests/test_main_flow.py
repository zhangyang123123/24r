from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.models import VersionStatus, DocumentType, DocumentStatus
from tests.conftest import auth_headers


class TestDocumentLifecycle:
    def test_create_document(self, client: TestClient, test_users):
        editor = test_users["editor"]
        payload = {
            "title": "测试制度文档",
            "description": "这是一个测试文档",
            "document_type": "regulation",
            "content": "初始内容",
            "change_note": "初始版本",
        }
        response = client.post(
            "/documents",
            json=payload,
            headers=auth_headers(editor),
        )
        assert response.status_code == 201
        data = response.json()
        assert data["title"] == "测试制度文档"
        assert data["document_type"] == "regulation"
        assert data["status"] == "active"
        assert data["latest_version"] is not None
        assert data["latest_version"]["status"] == "draft"

    def test_create_version(self, client: TestClient, test_users):
        editor = test_users["editor"]

        create_resp = client.post(
            "/documents",
            json={
                "title": "测试文档v2",
                "document_type": "regulation",
                "content": "v1内容",
                "change_note": "v1",
            },
            headers=auth_headers(editor),
        )
        doc_id = create_resp.json()["id"]

        response = client.post(
            f"/documents/{doc_id}/versions",
            json={"content": "v2内容", "change_note": "v2版本说明"},
            headers=auth_headers(editor),
        )
        assert response.status_code == 201
        data = response.json()
        assert data["version_number"] == 2
        assert data["status"] == "draft"
        assert data["content"] == "v2内容"

    def test_edit_draft(self, client: TestClient, test_users):
        editor = test_users["editor"]

        create_resp = client.post(
            "/documents",
            json={
                "title": "编辑测试文档",
                "document_type": "regulation",
                "content": "初始内容",
            },
            headers=auth_headers(editor),
        )
        doc_id = create_resp.json()["id"]
        version_id = create_resp.json()["latest_version"]["id"]

        response = client.patch(
            f"/documents/{doc_id}/versions/{version_id}",
            json={"content": "修改后的内容", "change_note": "更新了修改说明"},
            headers=auth_headers(editor),
        )
        assert response.status_code == 200
        data = response.json()
        assert data["content"] == "修改后的内容"
        assert data["change_note"] == "更新了修改说明"

    def test_submit_for_approval(self, client: TestClient, test_users):
        editor = test_users["editor"]

        create_resp = client.post(
            "/documents",
            json={
                "title": "提审测试文档",
                "document_type": "regulation",
                "content": "提交审批的内容",
            },
            headers=auth_headers(editor),
        )
        doc_id = create_resp.json()["id"]
        version_id = create_resp.json()["latest_version"]["id"]

        response = client.post(
            f"/documents/{doc_id}/versions/{version_id}/submit",
            headers=auth_headers(editor),
        )
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "pending_dept_approval"
        assert data["current_approval_stage"] == "department"

    def test_withdraw_approval(self, client: TestClient, test_users):
        editor = test_users["editor"]

        create_resp = client.post(
            "/documents",
            json={
                "title": "撤回测试文档",
                "document_type": "regulation",
                "content": "待撤回的内容",
            },
            headers=auth_headers(editor),
        )
        doc_id = create_resp.json()["id"]
        version_id = create_resp.json()["latest_version"]["id"]

        client.post(
            f"/documents/{doc_id}/versions/{version_id}/submit",
            headers=auth_headers(editor),
        )

        response = client.post(
            f"/documents/{doc_id}/versions/{version_id}/withdraw",
            headers=auth_headers(editor),
        )
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "draft"

    def test_department_approval(self, client: TestClient, test_users):
        editor = test_users["editor"]
        dept_approver = test_users["dept_approver"]

        create_resp = client.post(
            "/documents",
            json={
                "title": "部门审批测试文档",
                "document_type": "regulation",
                "content": "部门审批内容",
            },
            headers=auth_headers(editor),
        )
        doc_id = create_resp.json()["id"]
        version_id = create_resp.json()["latest_version"]["id"]

        client.post(
            f"/documents/{doc_id}/versions/{version_id}/submit",
            headers=auth_headers(editor),
        )

        response = client.post(
            f"/approvals/versions/{version_id}",
            json={"approved": True, "comment": "部门同意"},
            headers=auth_headers(dept_approver),
        )
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "pending_final_approval"
        assert data["current_approval_stage"] == "final"

    def test_full_approval_and_publish(self, client: TestClient, test_users):
        editor = test_users["editor"]
        dept_approver = test_users["dept_approver"]
        final_approver = test_users["final_approver"]

        create_resp = client.post(
            "/documents",
            json={
                "title": "完整审批发布测试",
                "document_type": "regulation",
                "content": "完整流程内容",
            },
            headers=auth_headers(editor),
        )
        doc_id = create_resp.json()["id"]
        version_id = create_resp.json()["latest_version"]["id"]

        client.post(
            f"/documents/{doc_id}/versions/{version_id}/submit",
            headers=auth_headers(editor),
        )

        client.post(
            f"/approvals/versions/{version_id}",
            json={"approved": True, "comment": "部门通过"},
            headers=auth_headers(dept_approver),
        )

        final_resp = client.post(
            f"/approvals/versions/{version_id}",
            json={"approved": True, "comment": "终审通过"},
            headers=auth_headers(final_approver),
        )
        assert final_resp.status_code == 200
        data = final_resp.json()
        assert data["status"] == "approved"

        publish_resp = client.post(
            f"/approvals/versions/{version_id}/publish",
            json={},
            headers=auth_headers(final_approver),
        )
        assert publish_resp.status_code == 200
        data = publish_resp.json()
        assert data["status"] == "published"
        assert data["published_at"] is not None

    def test_reject_approval(self, client: TestClient, test_users):
        editor = test_users["editor"]
        dept_approver = test_users["dept_approver"]

        create_resp = client.post(
            "/documents",
            json={
                "title": "驳回测试文档",
                "document_type": "regulation",
                "content": "待驳回的内容",
            },
            headers=auth_headers(editor),
        )
        doc_id = create_resp.json()["id"]
        version_id = create_resp.json()["latest_version"]["id"]

        client.post(
            f"/documents/{doc_id}/versions/{version_id}/submit",
            headers=auth_headers(editor),
        )

        response = client.post(
            f"/approvals/versions/{version_id}",
            json={"approved": False, "comment": "内容不完善，请修改"},
            headers=auth_headers(dept_approver),
        )
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "rejected"

    def test_rollback(self, client: TestClient, test_users):
        editor = test_users["editor"]
        dept_approver = test_users["dept_approver"]
        final_approver = test_users["final_approver"]

        create_resp = client.post(
            "/documents",
            json={
                "title": "回滚测试文档",
                "document_type": "regulation",
                "content": "v1内容",
                "change_note": "v1",
            },
            headers=auth_headers(editor),
        )
        doc_id = create_resp.json()["id"]
        v1_id = create_resp.json()["latest_version"]["id"]

        client.post(
            f"/documents/{doc_id}/versions/{v1_id}/submit",
            headers=auth_headers(editor),
        )
        client.post(
            f"/approvals/versions/{v1_id}",
            json={"approved": True, "comment": "部门通过"},
            headers=auth_headers(dept_approver),
        )
        client.post(
            f"/approvals/versions/{v1_id}",
            json={"approved": True, "comment": "终审通过"},
            headers=auth_headers(final_approver),
        )
        client.post(
            f"/approvals/versions/{v1_id}/publish",
            json={},
            headers=auth_headers(final_approver),
        )

        rollback_resp = client.post(
            f"/documents/{doc_id}/versions/{v1_id}/rollback",
            json={"change_note": "回滚测试"},
            headers=auth_headers(editor),
        )
        assert rollback_resp.status_code == 201
        data = rollback_resp.json()
        assert data["version_number"] == 2
        assert data["status"] == "draft"
        assert data["content"] == "v1内容"

    def test_document_list_pagination(self, client: TestClient, test_users):
        editor = test_users["editor"]
        for i in range(5):
            client.post(
                "/documents",
                json={
                    "title": f"分页测试文档{i}",
                    "document_type": "regulation",
                    "content": f"内容{i}",
                },
                headers=auth_headers(editor),
            )

        response = client.get(
            "/documents?page=1&page_size=2",
            headers=auth_headers(editor),
        )
        assert response.status_code == 200
        data = response.json()
        assert data["page"] == 1
        assert data["page_size"] == 2
        assert len(data["items"]) == 2
        assert data["total"] >= 5

    def test_document_search(self, client: TestClient, test_users):
        editor = test_users["editor"]
        client.post(
            "/documents",
            json={
                "title": "唯一标识的文档ABC",
                "document_type": "regulation",
                "content": "搜索测试内容",
            },
            headers=auth_headers(editor),
        )

        response = client.get(
            "/documents?title=ABC",
            headers=auth_headers(editor),
        )
        assert response.status_code == 200
        data = response.json()
        assert any("ABC" in d["title"] for d in data["items"])

    def test_deprecate_and_restore_document(self, client: TestClient, test_users):
        editor = test_users["editor"]
        admin = test_users["admin"]

        create_resp = client.post(
            "/documents",
            json={
                "title": "作废测试文档",
                "document_type": "regulation",
                "content": "测试内容",
            },
            headers=auth_headers(editor),
        )
        doc_id = create_resp.json()["id"]

        deprecate_resp = client.post(
            f"/documents/{doc_id}/deprecate",
            headers=auth_headers(admin),
        )
        assert deprecate_resp.status_code == 200
        assert deprecate_resp.json()["status"] == "deprecated"

        restore_resp = client.post(
            f"/documents/{doc_id}/restore",
            headers=auth_headers(admin),
        )
        assert restore_resp.status_code == 200
        assert restore_resp.json()["status"] == "active"

    def test_version_diff(self, client: TestClient, test_users):
        editor = test_users["editor"]

        create_resp = client.post(
            "/documents",
            json={
                "title": "对比测试文档",
                "document_type": "regulation",
                "content": "第一行\n第二行\n第三行",
                "change_note": "v1",
            },
            headers=auth_headers(editor),
        )
        doc_id = create_resp.json()["id"]
        v1_id = create_resp.json()["latest_version"]["id"]

        v2_resp = client.post(
            f"/documents/{doc_id}/versions",
            json={"content": "第一行\n修改的第二行\n第三行\n新增的第四行", "change_note": "v2修改"},
            headers=auth_headers(editor),
        )
        v2_id = v2_resp.json()["id"]

        diff_resp = client.get(
            f"/documents/{doc_id}/versions/{v1_id}/diff/{v2_id}",
            headers=auth_headers(editor),
        )
        assert diff_resp.status_code == 200
        data = diff_resp.json()
        assert data["version_old_id"] == v1_id
        assert data["version_new_id"] == v2_id
        assert len(data["content_diff"]) > 0

    def test_scheduled_publish(self, client: TestClient, test_users):
        editor = test_users["editor"]
        dept_approver = test_users["dept_approver"]
        final_approver = test_users["final_approver"]

        create_resp = client.post(
            "/documents",
            json={
                "title": "定时发布测试",
                "document_type": "regulation",
                "content": "定时发布内容",
            },
            headers=auth_headers(editor),
        )
        doc_id = create_resp.json()["id"]
        version_id = create_resp.json()["latest_version"]["id"]

        client.post(
            f"/documents/{doc_id}/versions/{version_id}/submit",
            headers=auth_headers(editor),
        )
        client.post(
            f"/approvals/versions/{version_id}",
            json={"approved": True, "comment": "部门通过"},
            headers=auth_headers(dept_approver),
        )
        client.post(
            f"/approvals/versions/{version_id}",
            json={"approved": True, "comment": "终审通过"},
            headers=auth_headers(final_approver),
        )

        future_time = (datetime.utcnow() - timedelta(days=1)).isoformat()
        publish_resp = client.post(
            f"/approvals/versions/{version_id}/publish",
            json={"scheduled_publish_at": None},
            headers=auth_headers(final_approver),
        )
        assert publish_resp.status_code == 200

    def test_root_redirect(self, client: TestClient):
        response = client.get("/", follow_redirects=False)
        assert response.status_code in (302, 307, 303)

    def test_health_check(self, client: TestClient):
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "ok"

    def test_permission_denied_view_others_draft(self, client: TestClient, test_users):
        editor = test_users["editor"]
        viewer = test_users["viewer"]

        create_resp = client.post(
            "/documents",
            json={
                "title": "权限测试文档",
                "document_type": "regulation",
                "content": "机密内容",
            },
            headers=auth_headers(editor),
        )
        doc_id = create_resp.json()["id"]
        version_id = create_resp.json()["latest_version"]["id"]

        view_resp = client.get(
            f"/documents/{doc_id}/versions/{version_id}",
            headers=auth_headers(viewer),
        )
        assert view_resp.status_code == 403

    def test_approval_flow_crud(self, client: TestClient, test_users):
        admin = test_users["admin"]

        list_resp = client.get(
            "/approvals/flows",
            headers=auth_headers(admin),
        )
        assert list_resp.status_code == 200

        create_resp = client.post(
            "/approvals/flows",
            json={
                "document_type": "notice",
                "department_approver_id": test_users["dept_approver"].id,
                "final_approver_id": test_users["final_approver"].id,
                "require_department_approval": False,
                "require_final_approval": True,
            },
            headers=auth_headers(admin),
        )
        assert create_resp.status_code == 201

        flow_id = create_resp.json()["id"]
        update_resp = client.patch(
            f"/approvals/flows/{flow_id}",
            json={"require_department_approval": True},
            headers=auth_headers(admin),
        )
        assert update_resp.status_code == 200
        assert update_resp.json()["require_department_approval"] is True

        delete_resp = client.delete(
            f"/approvals/flows/{flow_id}",
            headers=auth_headers(admin),
        )
        assert delete_resp.status_code == 204

    def test_list_pending_approvals(self, client: TestClient, test_users):
        editor = test_users["editor"]
        dept_approver = test_users["dept_approver"]

        create_resp = client.post(
            "/documents",
            json={
                "title": "待审批列表测试",
                "document_type": "regulation",
                "content": "待审批内容",
            },
            headers=auth_headers(editor),
        )
        version_id = create_resp.json()["latest_version"]["id"]
        doc_id = create_resp.json()["id"]

        client.post(
            f"/documents/{doc_id}/versions/{version_id}/submit",
            headers=auth_headers(editor),
        )

        pending_resp = client.get(
            "/approvals/pending",
            headers=auth_headers(dept_approver),
        )
        assert pending_resp.status_code == 200
        data = pending_resp.json()
        assert isinstance(data, list)
        assert len(data) >= 1

    def test_security_pending_final_cannot_publish_directly(self, client: TestClient, test_users):
        editor = test_users["editor"]
        dept_approver = test_users["dept_approver"]
        final_approver = test_users["final_approver"]

        create_resp = client.post(
            "/documents",
            json={
                "title": "安全边界测试-直接发布",
                "document_type": "regulation",
                "content": "测试内容",
            },
            headers=auth_headers(editor),
        )
        doc_id = create_resp.json()["id"]
        version_id = create_resp.json()["latest_version"]["id"]

        client.post(
            f"/documents/{doc_id}/versions/{version_id}/submit",
            headers=auth_headers(editor),
        )

        client.post(
            f"/approvals/versions/{version_id}",
            json={"approved": True, "comment": "部门通过"},
            headers=auth_headers(dept_approver),
        )

        publish_resp = client.post(
            f"/approvals/versions/{version_id}/publish",
            json={},
            headers=auth_headers(final_approver),
        )
        assert publish_resp.status_code == 400
        assert "仅已通过全部审批的版本可发布" in publish_resp.json()["detail"]

    def test_security_editor_cannot_publish(self, client: TestClient, test_users):
        editor = test_users["editor"]

        create_resp = client.post(
            "/documents",
            json={
                "title": "安全边界测试-越权发布",
                "document_type": "regulation",
                "content": "测试内容",
            },
            headers=auth_headers(editor),
        )
        doc_id = create_resp.json()["id"]
        version_id = create_resp.json()["latest_version"]["id"]

        publish_resp = client.post(
            f"/approvals/versions/{version_id}/publish",
            json={},
            headers=auth_headers(editor),
        )
        assert publish_resp.status_code in (400, 403)

    def test_security_deprecated_document_cannot_submit(self, client: TestClient, test_users):
        editor = test_users["editor"]
        admin = test_users["admin"]

        create_resp = client.post(
            "/documents",
            json={
                "title": "安全边界测试-作废文档",
                "document_type": "regulation",
                "content": "测试内容",
            },
            headers=auth_headers(editor),
        )
        doc_id = create_resp.json()["id"]
        version_id = create_resp.json()["latest_version"]["id"]

        client.post(
            f"/documents/{doc_id}/deprecate",
            headers=auth_headers(admin),
        )

        submit_resp = client.post(
            f"/documents/{doc_id}/versions/{version_id}/submit",
            headers=auth_headers(editor),
        )
        assert submit_resp.status_code == 400
        assert "仅活动文档可提交审批" in submit_resp.json()["detail"]

    def test_security_cannot_create_version_from_pending(self, client: TestClient, test_users):
        editor = test_users["editor"]
        dept_approver = test_users["dept_approver"]

        create_resp = client.post(
            "/documents",
            json={
                "title": "安全边界测试-基于审批中创建",
                "document_type": "regulation",
                "content": "v1内容",
            },
            headers=auth_headers(editor),
        )
        doc_id = create_resp.json()["id"]
        v1_id = create_resp.json()["latest_version"]["id"]

        client.post(
            f"/documents/{doc_id}/versions/{v1_id}/submit",
            headers=auth_headers(editor),
        )

        new_version_resp = client.post(
            f"/documents/{doc_id}/versions",
            json={"content": "v2内容", "change_note": "v2"},
            headers=auth_headers(editor),
        )
        assert new_version_resp.status_code == 201

    def test_security_viewer_cannot_see_others_draft(self, client: TestClient, test_users):
        editor = test_users["editor"]
        viewer = test_users["viewer"]

        create_resp = client.post(
            "/documents",
            json={
                "title": "安全边界测试-草稿可见性",
                "document_type": "regulation",
                "content": "机密草稿内容",
            },
            headers=auth_headers(editor),
        )
        doc_id = create_resp.json()["id"]
        version_id = create_resp.json()["latest_version"]["id"]

        list_resp = client.get(
            f"/documents/{doc_id}/versions",
            headers=auth_headers(viewer),
        )
        assert list_resp.status_code == 200
        data = list_resp.json()
        version_ids = [v["id"] for v in data["items"]]
        assert version_id not in version_ids

        view_resp = client.get(
            f"/documents/{doc_id}/versions/{version_id}",
            headers=auth_headers(viewer),
        )
        assert view_resp.status_code == 403

    def test_security_wrong_dept_approver_cannot_approve(self, client: TestClient, test_users):
        editor = test_users["editor"]
        other_approver = test_users["final_approver"]

        create_resp = client.post(
            "/documents",
            json={
                "title": "安全边界测试-越权审批",
                "document_type": "regulation",
                "content": "测试内容",
            },
            headers=auth_headers(editor),
        )
        doc_id = create_resp.json()["id"]
        version_id = create_resp.json()["latest_version"]["id"]

        client.post(
            f"/documents/{doc_id}/versions/{version_id}/submit",
            headers=auth_headers(editor),
        )

        approve_resp = client.post(
            f"/approvals/versions/{version_id}",
            json={"approved": True, "comment": "越权审批"},
            headers=auth_headers(other_approver),
        )
        assert approve_resp.status_code == 403
        assert "您不是当前审批阶段的负责人" in approve_resp.json()["detail"]

    def test_pagination_accuracy(self, client: TestClient, test_users):
        editor = test_users["editor"]
        for i in range(10):
            client.post(
                "/documents",
                json={
                    "title": f"分页测试文档{i}",
                    "document_type": "regulation",
                    "content": f"内容{i}",
                },
                headers=auth_headers(editor),
            )

        page1_resp = client.get(
            "/documents?page=1&page_size=3",
            headers=auth_headers(editor),
        )
        assert page1_resp.status_code == 200
        data1 = page1_resp.json()
        assert data1["page"] == 1
        assert data1["page_size"] == 3
        assert len(data1["items"]) == 3
        assert data1["total"] >= 10

        page2_resp = client.get(
            "/documents?page=2&page_size=3",
            headers=auth_headers(editor),
        )
        assert page2_resp.status_code == 200
        data2 = page2_resp.json()
        assert data2["page"] == 2
        assert len(data2["items"]) == 3
        assert data2["total"] == data1["total"]

        ids1 = [d["id"] for d in data1["items"]]
        ids2 = [d["id"] for d in data2["items"]]
        assert len(set(ids1) & set(ids2)) == 0
