"""Knowledge Base API endpoints"""
import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from datetime import datetime

from sage.modules.auth import get_current_user
from sage.core.database import pool
from sage.modules.knowledge.services.permission_service import permission_service

router = APIRouter(prefix="/knowledge-bases", tags=["knowledge-bases"])


class KnowledgeBaseCreate(BaseModel):
    """Create knowledge base request"""
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = Field(None, max_length=500)


class KnowledgeBaseUpdate(BaseModel):
    """Update knowledge base request"""
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = Field(None, max_length=500)
    status: Optional[str] = Field(None, pattern=r"^(active|archived)$")


class KnowledgeBaseResponse(BaseModel):
    """Knowledge base response"""
    id: str
    workspace_id: str
    name: str
    description: Optional[str]
    status: str
    role: str
    created_at: datetime

    class Config:
        from_attributes = True


class KnowledgeBaseMemberResponse(BaseModel):
    """Knowledge base member response"""
    user_id: str
    username: str
    display_name: str
    role: str
    created_at: datetime


class KnowledgeBaseMemberUpdate(BaseModel):
    """Update knowledge base member role"""
    role: str = Field(..., pattern=r"^(owner|editor|viewer)$")


class InviteKBMemberRequest(BaseModel):
    """Invite member to knowledge base"""
    username: str
    role: str = Field(..., pattern=r"^(owner|editor|viewer)$")


@router.get("/workspaces/{workspace_id}/knowledge-bases", response_model=List[KnowledgeBaseResponse])
async def list_knowledge_bases(
    workspace_id: str,
    current_user: dict = Depends(get_current_user)
):
    """List knowledge bases in a workspace"""
    # Check workspace access
    if not await permission_service.can_access_workspace(current_user["id"], workspace_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access to this workspace"
        )

    knowledge_bases = await permission_service.get_user_allowed_knowledge_bases(
        current_user["id"], workspace_id
    )

    return [
        KnowledgeBaseResponse(
            id=kb["id"],
            workspace_id=workspace_id,
            name=kb["name"],
            description=kb["description"],
            status=kb["status"],
            role=kb["role"],
            created_at=kb["created_at"]
        )
        for kb in knowledge_bases
    ]


@router.post("/workspaces/{workspace_id}/knowledge-bases", response_model=KnowledgeBaseResponse, status_code=status.HTTP_201_CREATED)
async def create_knowledge_base(
    workspace_id: str,
    kb_data: KnowledgeBaseCreate,
    current_user: dict = Depends(get_current_user)
):
    """Create a new knowledge base"""
    # Check workspace access (must be member)
    if not await permission_service.can_access_workspace(current_user["id"], workspace_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access to this workspace"
        )

    user_id = current_user["id"]

    async with pool.connection() as conn:
        # Create knowledge base
        kb_id = uuid.uuid4()
        result = await conn.execute(
            """
            INSERT INTO knowledge_bases (id, workspace_id, name, description, status, created_by, created_at, updated_at)
            VALUES (%s, %s, %s, %s, 'active', %s, NOW(), NOW())
            RETURNING id, workspace_id, name, description, status, created_at
            """,
            (kb_id, workspace_id, kb_data.name, kb_data.description, user_id)
        )
        row = await result.fetchone()

        # Add creator as owner
        await conn.execute(
            """
            INSERT INTO knowledge_base_members (id, knowledge_base_id, user_id, role, created_at)
            VALUES (%s, %s, %s, 'owner', NOW())
            """,
            (uuid.uuid4(), kb_id, user_id)
        )

    return KnowledgeBaseResponse(
        id=str(row[0]),
        workspace_id=str(row[1]),
        name=row[2],
        description=row[3],
        status=row[4],
        role="owner",
        created_at=row[5]
    )


@router.get("/{knowledge_base_id}", response_model=KnowledgeBaseResponse)
async def get_knowledge_base(
    knowledge_base_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Get a knowledge base by ID"""
    # Check access
    if not await permission_service.can_access_knowledge_base(current_user["id"], knowledge_base_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access to this knowledge base"
        )

    async with pool.connection() as conn:
        result = await conn.execute(
            """
            SELECT kb.id, kb.workspace_id, kb.name, kb.description, kb.status, kb.created_at
            FROM knowledge_bases kb
            WHERE kb.id = %s
            """,
            (knowledge_base_id,)
        )
        row = await result.fetchone()

        # Get user role
        role = await permission_service.get_user_knowledge_base_role(
            current_user["id"], knowledge_base_id
        )

    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Knowledge base not found"
        )

    return KnowledgeBaseResponse(
        id=str(row[0]),
        workspace_id=str(row[1]),
        name=row[2],
        description=row[3],
        status=row[4],
        role=role,
        created_at=row[5]
    )


@router.patch("/{knowledge_base_id}", response_model=KnowledgeBaseResponse)
async def update_knowledge_base(
    knowledge_base_id: str,
    kb_data: KnowledgeBaseUpdate,
    current_user: dict = Depends(get_current_user)
):
    """Update a knowledge base"""
    # Check permission (owner or editor)
    if not await permission_service.can_edit_knowledge_base(current_user["id"], knowledge_base_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No permission to edit this knowledge base"
        )

    async with pool.connection() as conn:
        # Build update query dynamically
        updates = []
        params = []
        if kb_data.name is not None:
            updates.append("name = %s")
            params.append(kb_data.name)
        if kb_data.description is not None:
            updates.append("description = %s")
            params.append(kb_data.description)
        if kb_data.status is not None:
            updates.append("status = %s")
            params.append(kb_data.status)

        if not updates:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No fields to update"
            )

        updates.append("updated_at = NOW()")
        params.append(knowledge_base_id)

        result = await conn.execute(
            f"""
            UPDATE knowledge_bases SET {', '.join(updates)}
            WHERE id = %s
            RETURNING id, workspace_id, name, description, status, created_at
            """,
            params
        )
        row = await result.fetchone()

        # Get user role
        role = await permission_service.get_user_knowledge_base_role(
            current_user["id"], knowledge_base_id
        )

    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Knowledge base not found"
        )

    return KnowledgeBaseResponse(
        id=str(row[0]),
        workspace_id=str(row[1]),
        name=row[2],
        description=row[3],
        status=row[4],
        role=role,
        created_at=row[5]
    )


@router.delete("/{knowledge_base_id}")
async def delete_knowledge_base(
    knowledge_base_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Delete a knowledge base"""
    # Check permission (only owner can delete)
    role = await permission_service.get_user_knowledge_base_role(
        current_user["id"], knowledge_base_id
    )
    if role != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only owner can delete knowledge base"
        )

    async with pool.connection() as conn:
        result = await conn.execute(
            "DELETE FROM knowledge_bases WHERE id = %s RETURNING id",
            (knowledge_base_id,)
        )
        if not await result.fetchone():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Knowledge base not found"
            )

    return {"message": "Knowledge base deleted successfully"}


@router.get("/{knowledge_base_id}/members", response_model=List[KnowledgeBaseMemberResponse])
async def list_knowledge_base_members(
    knowledge_base_id: str,
    current_user: dict = Depends(get_current_user)
):
    """List knowledge base members"""
    # Check access
    if not await permission_service.can_access_knowledge_base(current_user["id"], knowledge_base_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access to this knowledge base"
        )

    async with pool.connection() as conn:
        result = await conn.execute(
            """
            SELECT kbm.user_id, u.username, u.display_name, kbm.role, kbm.created_at
            FROM knowledge_base_members kbm
            JOIN users u ON u.id = kbm.user_id
            WHERE kbm.knowledge_base_id = %s
            ORDER BY kbm.created_at
            """,
            (knowledge_base_id,)
        )
        rows = await result.fetchall()

    return [
        KnowledgeBaseMemberResponse(
            user_id=str(row[0]),
            username=row[1],
            display_name=row[2],
            role=row[3],
            created_at=row[4]
        )
        for row in rows
    ]


@router.post("/{knowledge_base_id}/members", status_code=status.HTTP_201_CREATED)
async def invite_knowledge_base_member(
    knowledge_base_id: str,
    request: InviteKBMemberRequest,
    current_user: dict = Depends(get_current_user)
):
    """Invite a user to knowledge base"""
    # Check permission (only owner can invite)
    if not await permission_service.can_manage_knowledge_base_members(current_user["id"], knowledge_base_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No permission to invite members"
        )

    async with pool.connection() as conn:
        # Find user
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
            "SELECT id FROM knowledge_base_members WHERE knowledge_base_id = %s AND user_id = %s",
            (knowledge_base_id, user_id)
        )
        if await result.fetchone():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="User is already a member"
            )

        # Add member
        await conn.execute(
            """
            INSERT INTO knowledge_base_members (id, knowledge_base_id, user_id, role, created_at)
            VALUES (%s, %s, %s, %s, NOW())
            """,
            (uuid.uuid4(), knowledge_base_id, user_id, request.role)
        )

    return {"message": "Member invited successfully"}


@router.patch("/{knowledge_base_id}/members/{user_id}", response_model=KnowledgeBaseMemberResponse)
async def update_knowledge_base_member(
    knowledge_base_id: str,
    user_id: str,
    request: KnowledgeBaseMemberUpdate,
    current_user: dict = Depends(get_current_user)
):
    """Update knowledge base member role"""
    # Check permission
    if not await permission_service.can_manage_knowledge_base_members(current_user["id"], knowledge_base_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only owner can update member roles"
        )

    # Cannot change owner's role
    target_role = await permission_service.get_user_knowledge_base_role(user_id, knowledge_base_id)
    if target_role == "owner":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot change owner's role"
        )

    async with pool.connection() as conn:
        result = await conn.execute(
            """
            UPDATE knowledge_base_members SET role = %s
            WHERE knowledge_base_id = %s AND user_id = %s
            RETURNING user_id, created_at
            """,
            (request.role, knowledge_base_id, user_id)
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

    return KnowledgeBaseMemberResponse(
        user_id=user_id,
        username=user_row[0],
        display_name=user_row[1],
        role=request.role,
        created_at=row[1]
    )


@router.delete("/{knowledge_base_id}/members/{user_id}")
async def remove_knowledge_base_member(
    knowledge_base_id: str,
    user_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Remove a member from knowledge base"""
    # Check permission
    if not await permission_service.can_manage_knowledge_base_members(current_user["id"], knowledge_base_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only owner can remove members"
        )

    # Cannot remove owner
    target_role = await permission_service.get_user_knowledge_base_role(user_id, knowledge_base_id)
    if target_role == "owner":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot remove knowledge base owner"
        )

    async with pool.connection() as conn:
        result = await conn.execute(
            "DELETE FROM knowledge_base_members WHERE knowledge_base_id = %s AND user_id = %s RETURNING id",
            (knowledge_base_id, user_id)
        )
        if not await result.fetchone():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Member not found"
            )

    return {"message": "Member removed successfully"}