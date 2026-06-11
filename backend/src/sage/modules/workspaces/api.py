"""Workspace API endpoints"""
import uuid
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from datetime import datetime

from sage.modules.auth import get_current_user
from sage.core.database import pool
from sage.modules.knowledge.services.permission_service import permission_service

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
            created_at=w["created_at"]
        )
        for w in workspaces
    ]


@router.post("", response_model=WorkspaceResponse, status_code=status.HTTP_201_CREATED)
async def create_workspace(
    workspace_data: WorkspaceCreate,
    current_user: dict = Depends(get_current_user)
):
    """Create a new workspace"""
    user_id = current_user["id"]

    async with pool.connection() as conn:
        # Check if slug is unique
        result = await conn.execute(
            "SELECT id FROM workspaces WHERE slug = %s",
            (workspace_data.slug,)
        )
        if await result.fetchone():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Workspace slug already exists"
            )

        # Create workspace
        workspace_id = uuid.uuid4()
        result = await conn.execute(
            """
            INSERT INTO workspaces (id, name, slug, created_by, created_at, updated_at)
            VALUES (%s, %s, %s, %s, NOW(), NOW())
            RETURNING id, name, slug, created_at
            """,
            (workspace_id, workspace_data.name, workspace_data.slug, user_id)
        )
        row = await result.fetchone()

        # Add creator as owner
        await conn.execute(
            """
            INSERT INTO workspace_members (id, workspace_id, user_id, role, created_at)
            VALUES (%s, %s, %s, 'owner', NOW())
            """,
            (uuid.uuid4(), workspace_id, user_id)
        )

    return WorkspaceResponse(
        id=str(row[0]),
        name=row[1],
        slug=row[2],
        role="owner",
        created_at=row[3]
    )


@router.get("/{workspace_id}", response_model=WorkspaceResponse)
async def get_workspace(
    workspace_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Get a workspace by ID"""
    # Check access
    if not await permission_service.can_access_workspace(current_user["id"], workspace_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access to this workspace"
        )

    async with pool.connection() as conn:
        result = await conn.execute(
            """
            SELECT w.id, w.name, w.slug, wm.role, w.created_at
            FROM workspaces w
            JOIN workspace_members wm ON wm.workspace_id = w.id
            WHERE w.id = %s AND wm.user_id = %s
            """,
            (workspace_id, current_user["id"])
        )
        row = await result.fetchone()

    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workspace not found"
        )

    return WorkspaceResponse(
        id=str(row[0]),
        name=row[1],
        slug=row[2],
        role=row[3],
        created_at=row[4]
    )


@router.patch("/{workspace_id}", response_model=WorkspaceResponse)
async def update_workspace(
    workspace_id: str,
    workspace_data: WorkspaceUpdate,
    current_user: dict = Depends(get_current_user)
):
    """Update a workspace"""
    # Check permission
    if not await permission_service.can_manage_workspace(current_user["id"], workspace_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No permission to manage this workspace"
        )

    async with pool.connection() as conn:
        result = await conn.execute(
            """
            UPDATE workspaces SET name = %s, updated_at = NOW()
            WHERE id = %s
            RETURNING id, name, slug, created_at
            """,
            (workspace_data.name, workspace_id)
        )
        row = await result.fetchone()

        # Get user role
        role = await permission_service.get_user_workspace_role(current_user["id"], workspace_id)

    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workspace not found"
        )

    return WorkspaceResponse(
        id=str(row[0]),
        name=row[1],
        slug=row[2],
        role=role,
        created_at=row[3]
    )


@router.get("/{workspace_id}/members", response_model=List[WorkspaceMemberResponse])
async def list_workspace_members(
    workspace_id: str,
    current_user: dict = Depends(get_current_user)
):
    """List workspace members"""
    # Check access
    if not await permission_service.can_access_workspace(current_user["id"], workspace_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access to this workspace"
        )

    async with pool.connection() as conn:
        result = await conn.execute(
            """
            SELECT wm.user_id, u.username, u.display_name, wm.role, wm.created_at
            FROM workspace_members wm
            JOIN users u ON u.id = wm.user_id
            WHERE wm.workspace_id = %s
            ORDER BY wm.created_at
            """,
            (workspace_id,)
        )
        rows = await result.fetchall()

    return [
        WorkspaceMemberResponse(
            user_id=str(row[0]),
            username=row[1],
            display_name=row[2],
            role=row[3],
            created_at=row[4]
        )
        for row in rows
    ]


@router.post("/{workspace_id}/members", status_code=status.HTTP_201_CREATED)
async def invite_workspace_member(
    workspace_id: str,
    request: InviteMemberRequest,
    current_user: dict = Depends(get_current_user)
):
    """Invite a user to workspace"""
    # Check permission
    if not await permission_service.can_manage_workspace(current_user["id"], workspace_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No permission to invite members"
        )

    async with pool.connection() as conn:
        # Find user by username
        result = await conn.execute(
            "SELECT id FROM users WHERE username = %s",
            (request.username,)
        )
        user_row = await result.fetchone()

        if not user_row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )

        user_id = user_row[0]

        # Check if already a member
        result = await conn.execute(
            "SELECT id FROM workspace_members WHERE workspace_id = %s AND user_id = %s",
            (workspace_id, user_id)
        )
        if await result.fetchone():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="User is already a member"
            )

        # Add member
        await conn.execute(
            """
            INSERT INTO workspace_members (id, workspace_id, user_id, role, created_at)
            VALUES (%s, %s, %s, %s, NOW())
            """,
            (uuid.uuid4(), workspace_id, user_id, request.role)
        )

    return {"message": "Member invited successfully"}


@router.patch("/{workspace_id}/members/{user_id}", response_model=WorkspaceMemberResponse)
async def update_workspace_member(
    workspace_id: str,
    user_id: str,
    request: WorkspaceMemberUpdate,
    current_user: dict = Depends(get_current_user)
):
    """Update workspace member role"""
    # Check permission (only owner can update roles)
    my_role = await permission_service.get_user_workspace_role(current_user["id"], workspace_id)
    if my_role != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only owner can update member roles"
        )

    # Cannot change owner's role
    target_role = await permission_service.get_user_workspace_role(user_id, workspace_id)
    if target_role == "owner":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot change owner's role"
        )

    async with pool.connection() as conn:
        result = await conn.execute(
            """
            UPDATE workspace_members SET role = %s
            WHERE workspace_id = %s AND user_id = %s
            RETURNING user_id, created_at
            """,
            (request.role, workspace_id, user_id)
        )
        row = await result.fetchone()

        if not row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Member not found"
            )

        # Get user info
        result = await conn.execute(
            "SELECT username, display_name FROM users WHERE id = %s",
            (user_id,)
        )
        user_row = await result.fetchone()

    return WorkspaceMemberResponse(
        user_id=user_id,
        username=user_row[0],
        display_name=user_row[1],
        role=request.role,
        created_at=row[1]
    )


@router.delete("/{workspace_id}/members/{user_id}")
async def remove_workspace_member(
    workspace_id: str,
    user_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Remove a member from workspace"""
    # Check permission
    my_role = await permission_service.get_user_workspace_role(current_user["id"], workspace_id)
    if my_role != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only owner can remove members"
        )

    # Cannot remove owner
    target_role = await permission_service.get_user_workspace_role(user_id, workspace_id)
    if target_role == "owner":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot remove workspace owner"
        )

    async with pool.connection() as conn:
        result = await conn.execute(
            "DELETE FROM workspace_members WHERE workspace_id = %s AND user_id = %s RETURNING id",
            (workspace_id, user_id)
        )
        if not await result.fetchone():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Member not found"
            )

    return {"message": "Member removed successfully"}