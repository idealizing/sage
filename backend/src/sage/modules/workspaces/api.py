"""Workspace API endpoints"""
import uuid
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from datetime import datetime

from sage.modules.auth import get_current_user
from sage.modules.knowledge.services.permission_service import permission_service
from sage.modules.workspaces.services.workspace_service import workspace_service

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


class WorkspaceCreate(BaseModel):
    """Create workspace request"""
    name: str = Field(..., min_length=1, max_length=100)
    slug: str = Field(..., min_length=1, max_length=50, pattern=r"^[a-z0-9-]+$")


class WorkspaceUpdate(BaseModel):
    """Update workspace request"""
    name: str = Field(..., min_length=1, max_length=100)


class WorkspaceResponse(BaseModel):
    """Workspace response"""
    id: str
    name: str
    slug: str
    role: str
    created_at: datetime

    class Config:
        from_attributes = True


class WorkspaceMemberResponse(BaseModel):
    """Workspace member response"""
    user_id: str
    username: str
    display_name: str
    role: str
    created_at: datetime


class WorkspaceMemberUpdate(BaseModel):
    """Update workspace member role"""
    role: str = Field(..., pattern=r"^(owner|admin|member)$")


class InviteMemberRequest(BaseModel):
    """Invite member request"""
    username: str
    role: str = Field(..., pattern=r"^(admin|member)$")


@router.get("", response_model=List[WorkspaceResponse])
async def list_workspaces(current_user: dict = Depends(get_current_user)):
    """List all workspaces the user has access to"""
    workspaces = await permission_service.get_user_workspaces(current_user["id"])
    return [
        WorkspaceResponse(
            id=w["id"],
            name=w["name"],
            slug=w["slug"],
            role=w["role"],
            created_at=w["created_at"],
        )
        for w in workspaces
    ]


@router.post("", response_model=WorkspaceResponse, status_code=status.HTTP_201_CREATED)
async def create_workspace(
    workspace_data: WorkspaceCreate,
    current_user: dict = Depends(get_current_user),
):
    """Create a new workspace"""
    if await workspace_service.slug_exists(workspace_data.slug):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Workspace slug already exists",
        )

    ws = await workspace_service.create_workspace(
        workspace_data.name, workspace_data.slug, current_user["id"]
    )
    return WorkspaceResponse(**ws, role="owner")


@router.get("/{workspace_id}", response_model=WorkspaceResponse)
async def get_workspace(
    workspace_id: str,
    current_user: dict = Depends(get_current_user),
):
    """Get a workspace by ID"""
    if not await permission_service.can_access_workspace(current_user["id"], workspace_id):
        raise HTTPException(403, detail="No access to this workspace")

    ws = await workspace_service.get_for_user(workspace_id, current_user["id"])
    if not ws:
        raise HTTPException(404, detail="Workspace not found")

    return WorkspaceResponse(**ws)


@router.patch("/{workspace_id}", response_model=WorkspaceResponse)
async def update_workspace(
    workspace_id: str,
    workspace_data: WorkspaceUpdate,
    current_user: dict = Depends(get_current_user),
):
    """Update a workspace"""
    if not await permission_service.can_manage_workspace(current_user["id"], workspace_id):
        raise HTTPException(403, detail="No permission to manage this workspace")

    ws = await workspace_service.update(workspace_id, workspace_data.name)
    if not ws:
        raise HTTPException(404, detail="Workspace not found")

    role = await permission_service.get_user_workspace_role(current_user["id"], workspace_id)
    return WorkspaceResponse(**ws, role=role)


@router.get("/{workspace_id}/members", response_model=List[WorkspaceMemberResponse])
async def list_workspace_members(
    workspace_id: str,
    current_user: dict = Depends(get_current_user),
):
    """List workspace members"""
    if not await permission_service.can_access_workspace(current_user["id"], workspace_id):
        raise HTTPException(403, detail="No access to this workspace")

    members = await workspace_service.list_members(workspace_id)
    return [WorkspaceMemberResponse(**m) for m in members]


@router.post("/{workspace_id}/members", status_code=status.HTTP_201_CREATED)
async def invite_workspace_member(
    workspace_id: str,
    request: InviteMemberRequest,
    current_user: dict = Depends(get_current_user),
):
    """Invite a user to workspace"""
    if not await permission_service.can_manage_workspace(current_user["id"], workspace_id):
        raise HTTPException(403, detail="No permission to invite members")

    user_id = await workspace_service.find_user_by_username(request.username)
    if not user_id:
        raise HTTPException(404, detail="User not found")

    if await workspace_service.is_member(workspace_id, user_id):
        raise HTTPException(400, detail="User is already a member")

    await workspace_service.add_member(workspace_id, user_id, request.role)
    return {"message": "Member invited successfully"}


@router.patch("/{workspace_id}/members/{user_id}", response_model=WorkspaceMemberResponse)
async def update_workspace_member(
    workspace_id: str,
    user_id: str,
    request: WorkspaceMemberUpdate,
    current_user: dict = Depends(get_current_user),
):
    """Update workspace member role"""
    my_role = await permission_service.get_user_workspace_role(current_user["id"], workspace_id)
    if my_role != "owner":
        raise HTTPException(403, detail="Only owner can update member roles")

    target_role = await permission_service.get_user_workspace_role(user_id, workspace_id)
    if target_role == "owner":
        raise HTTPException(400, detail="Cannot change owner's role")

    member = await workspace_service.update_member_role(workspace_id, user_id, request.role)
    if not member:
        raise HTTPException(404, detail="Member not found")

    user_info = await workspace_service.get_user_info(user_id)
    return WorkspaceMemberResponse(
        user_id=user_id,
        username=user_info["username"],
        display_name=user_info["display_name"],
        role=request.role,
        created_at=member["created_at"],
    )


@router.delete("/{workspace_id}/members/{user_id}")
async def remove_workspace_member(
    workspace_id: str,
    user_id: str,
    current_user: dict = Depends(get_current_user),
):
    """Remove a member from workspace"""
    my_role = await permission_service.get_user_workspace_role(current_user["id"], workspace_id)
    if my_role != "owner":
        raise HTTPException(403, detail="Only owner can remove members")

    target_role = await permission_service.get_user_workspace_role(user_id, workspace_id)
    if target_role == "owner":
        raise HTTPException(400, detail="Cannot remove workspace owner")

    if not await workspace_service.remove_member(workspace_id, user_id):
        raise HTTPException(404, detail="Member not found")

    return {"message": "Member removed successfully"}
