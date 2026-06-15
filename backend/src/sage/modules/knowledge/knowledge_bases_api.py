"""Knowledge Base API endpoints"""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from datetime import datetime

from sage.modules.auth import get_current_user
from sage.modules.knowledge.services.permission_service import permission_service
from sage.modules.knowledge.services.kb_service import kb_service

router = APIRouter(prefix="/knowledge-bases", tags=["knowledge-bases"])


class KnowledgeBaseCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = Field(None, max_length=500)


class KnowledgeBaseUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = Field(None, max_length=500)
    status: Optional[str] = Field(None, pattern=r"^(active|archived)$")


class KnowledgeBaseResponse(BaseModel):
    id: str
    workspace_id: str
    name: str
    description: Optional[str]
    status: str
    role: str
    created_at: datetime
    updated_at: Optional[datetime] = None
    document_count: Optional[int] = None
    ready_document_count: Optional[int] = None
    processing_document_count: Optional[int] = None
    failed_document_count: Optional[int] = None
    chunk_count: Optional[int] = None
    total_size_bytes: Optional[int] = None
    agent_count: Optional[int] = None

    class Config:
        from_attributes = True


class KnowledgeBaseMemberResponse(BaseModel):
    user_id: str
    username: str
    display_name: str
    role: str
    created_at: datetime


class KnowledgeBaseMemberUpdate(BaseModel):
    role: str = Field(..., pattern=r"^(owner|editor|viewer)$")


class InviteKBMemberRequest(BaseModel):
    username: str
    role: str = Field(..., pattern=r"^(owner|editor|viewer)$")


# ---------------------------------------------------------------------------
# KB list / detail
# ---------------------------------------------------------------------------

@router.get("/workspaces/{workspace_id}/knowledge-bases", response_model=List[KnowledgeBaseResponse])
async def list_knowledge_bases(
    workspace_id: str,
    include_archived: bool = False,
    current_user: dict = Depends(get_current_user),
):
    kbs = await kb_service.list_with_stats(
        workspace_id, current_user["id"], include_archived=include_archived
    )
    return [KnowledgeBaseResponse(**kb) for kb in kbs]


@router.post("/workspaces/{workspace_id}/knowledge-bases",
             response_model=KnowledgeBaseResponse, status_code=status.HTTP_201_CREATED)
async def create_knowledge_base(
    workspace_id: str,
    kb_data: KnowledgeBaseCreate,
    current_user: dict = Depends(get_current_user),
):
    if not await permission_service.can_manage_workspace(current_user["id"], workspace_id):
        raise HTTPException(403, detail="No permission to create knowledge base")
    kb = await kb_service.create(
        workspace_id, kb_data.name, kb_data.description or "", current_user["id"]
    )
    return KnowledgeBaseResponse(**kb)


@router.get("/{knowledge_base_id}", response_model=KnowledgeBaseResponse)
async def get_knowledge_base(
    knowledge_base_id: str,
    current_user: dict = Depends(get_current_user),
):
    # Three-state: KB exists → check membership → return or 403.
    # If the KB doesn't exist at all, return 404 (never 403 for unknown ids).
    kb = await kb_service.get_by_id(knowledge_base_id)
    if not kb:
        raise HTTPException(404, detail="Knowledge base not found")

    role = await kb_service.get_member_role(knowledge_base_id, current_user["id"])
    if role is None:
        raise HTTPException(403, detail="No access to this knowledge base")

    kb["role"] = role
    stats = await kb_service.aggregate_stats([knowledge_base_id])
    kb.update(stats.get(knowledge_base_id, {}))
    return KnowledgeBaseResponse(**kb)


@router.patch("/{knowledge_base_id}", response_model=KnowledgeBaseResponse)
async def update_knowledge_base(
    knowledge_base_id: str,
    kb_data: KnowledgeBaseUpdate,
    current_user: dict = Depends(get_current_user),
):
    role = await kb_service.get_member_role(knowledge_base_id, current_user["id"])
    if role not in ("owner", "editor"):
        raise HTTPException(403, detail="No permission to update knowledge base")
    if kb_data.status is not None and role != "owner":
        raise HTTPException(403, detail="Only owner can change status")

    data = kb_data.model_dump(exclude_unset=True)
    kb = await kb_service.update(knowledge_base_id, data)
    if not kb:
        raise HTTPException(404, detail="Knowledge base not found")
    kb["role"] = role
    return KnowledgeBaseResponse(**kb)


@router.delete("/{knowledge_base_id}")
async def delete_knowledge_base(
    knowledge_base_id: str,
    current_user: dict = Depends(get_current_user),
):
    role = await kb_service.get_member_role(knowledge_base_id, current_user["id"])
    if role != "owner":
        raise HTTPException(403, detail="Only owner can delete knowledge base")
    await kb_service.hard_delete(knowledge_base_id)
    return {"message": "Knowledge base deleted"}


# ---------------------------------------------------------------------------
# Members
# ---------------------------------------------------------------------------

@router.get("/{knowledge_base_id}/members", response_model=List[KnowledgeBaseMemberResponse])
async def list_knowledge_base_members(
    knowledge_base_id: str,
    current_user: dict = Depends(get_current_user),
):
    role = await kb_service.get_member_role(knowledge_base_id, current_user["id"])
    if role is None:
        raise HTTPException(403, detail="No access to this knowledge base")
    members = await kb_service.list_members(knowledge_base_id)
    return [KnowledgeBaseMemberResponse(**m) for m in members]


@router.post("/{knowledge_base_id}/members", status_code=status.HTTP_201_CREATED)
async def invite_knowledge_base_member(
    knowledge_base_id: str,
    request: InviteKBMemberRequest,
    current_user: dict = Depends(get_current_user),
):
    role = await kb_service.get_member_role(knowledge_base_id, current_user["id"])
    if role not in ("owner", "editor"):
        raise HTTPException(403, detail="No permission to invite members")

    user_id = await kb_service.find_user(request.username)
    if not user_id:
        raise HTTPException(404, detail="User not found")
    if await kb_service.is_member(knowledge_base_id, user_id):
        raise HTTPException(400, detail="User is already a member")

    await kb_service.add_member(knowledge_base_id, user_id, request.role)
    return {"message": "Member invited successfully"}


@router.patch("/{knowledge_base_id}/members/{user_id}", response_model=KnowledgeBaseMemberResponse)
async def update_knowledge_base_member(
    knowledge_base_id: str,
    user_id: str,
    request: KnowledgeBaseMemberUpdate,
    current_user: dict = Depends(get_current_user),
):
    my_role = await kb_service.get_member_role(knowledge_base_id, current_user["id"])
    if my_role != "owner" and not (
        my_role == "editor" and current_user["id"] == user_id and request.role == "viewer"
    ):
        raise HTTPException(403, detail="No permission to update member role")

    target_role = await kb_service.get_member_role(knowledge_base_id, user_id)
    if target_role == "owner":
        raise HTTPException(400, detail="Cannot change owner's role")

    member = await kb_service.update_member(knowledge_base_id, user_id, request.role)
    if not member:
        raise HTTPException(404, detail="Member not found")

    # Fetch username/display_name for the response
    from sage.modules.workspaces.services.workspace_service import workspace_service
    user_info = await workspace_service.get_user_info(user_id)
    return KnowledgeBaseMemberResponse(
        user_id=user_id,
        username=user_info["username"],
        display_name=user_info["display_name"],
        role=request.role,
        created_at=member["created_at"],
    )


@router.delete("/{knowledge_base_id}/members/{user_id}")
async def remove_knowledge_base_member(
    knowledge_base_id: str,
    user_id: str,
    current_user: dict = Depends(get_current_user),
):
    my_role = await kb_service.get_member_role(knowledge_base_id, current_user["id"])
    if my_role != "owner":
        raise HTTPException(403, detail="Only owner can remove members")

    target_role = await kb_service.get_member_role(knowledge_base_id, user_id)
    if target_role == "owner":
        raise HTTPException(400, detail="Cannot remove knowledge base owner")

    if not await kb_service.remove_member(knowledge_base_id, user_id):
        raise HTTPException(404, detail="Member not found")

    return {"message": "Member removed successfully"}
