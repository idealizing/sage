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
    """Knowledge base response.

    Aggregation fields (document_count, ready_document_count, etc.) are
    populated by the list endpoint via batched aggregation queries; on the
    single-KB endpoints (get/update/create) they are None unless explicitly
    fetched separately. Frontend should treat them as optional.
    """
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


_EMPTY_KB_STATS: dict = {
    "document_count": 0,
    "ready_document_count": 0,
    "processing_document_count": 0,
    "failed_document_count": 0,
    "total_size_bytes": 0,
    "chunk_count": 0,
    "agent_count": 0,
}


async def _aggregate_kb_stats(kb_ids: List[str]) -> dict[str, dict]:
    """Compute per-KB aggregation stats in one round-trip per aggregate.

    Returns ``{kb_id: {document_count, ready_document_count,
    processing_document_count, failed_document_count, total_size_bytes,
    chunk_count, agent_count}}``. Missing kb_ids get the zero-default
    via ``_EMPTY_KB_STATS`` at the call site.

    Shared by ``list_knowledge_bases`` and ``get_knowledge_base`` so the
    single-KB GET returns the same shape the management UI expects on
    direct refresh of /knowledge/:kbId.
    """
    if not kb_ids:
        return {}

    stats_by_kb: dict[str, dict] = {kb_id: dict(_EMPTY_KB_STATS) for kb_id in kb_ids}

    async with pool.connection() as conn:
        # 1. Document counts by status per KB. The 'embedding' state is
        # written by worker.py between chunking and ready (stage11), so it
        # belongs in the processing bucket alongside parsing/chunking.
        doc_rows = await (await conn.execute(
            """
            SELECT knowledge_base_id,
                   COUNT(*) AS total,
                   COUNT(*) FILTER (WHERE status = 'ready') AS ready,
                   COUNT(*) FILTER (WHERE status IN ('parsing','chunking','embedding')) AS processing,
                   COUNT(*) FILTER (WHERE status = 'failed') AS failed,
                   COALESCE(SUM(file_size), 0) AS total_size
            FROM documents
            WHERE knowledge_base_id = ANY(%s::uuid[]) AND deleted_at IS NULL
            GROUP BY knowledge_base_id
            """,
            (kb_ids,),
        )).fetchall()
        for r in doc_rows:
            stats_by_kb[str(r[0])].update({
                "document_count": int(r[1] or 0),
                "ready_document_count": int(r[2] or 0),
                "processing_document_count": int(r[3] or 0),
                "failed_document_count": int(r[4] or 0),
                "total_size_bytes": int(r[5] or 0),
            })

        # 2. Chunk count per KB
        chunk_rows = await (await conn.execute(
            "SELECT knowledge_base_id, COUNT(*) FROM rag_chunks_new "
            "WHERE knowledge_base_id = ANY(%s::uuid[]) "
            "GROUP BY knowledge_base_id",
            (kb_ids,),
        )).fetchall()
        for r in chunk_rows:
            kb_id_str = str(r[0])
            if kb_id_str in stats_by_kb:
                stats_by_kb[kb_id_str]["chunk_count"] = int(r[1] or 0)

        # 3. Agent count per KB. NULL allowed_kb_ids = "all KBs in workspace"
        # for that agent; explicit array = subset. ``kb.status = 'active'``
        # in the JOIN mirrors ``permission_service._can_agent_access_kb``:
        # archived KBs are not accessible to any agent (including those with
        # NULL allowed_kb_ids), so they must report ``agent_count = 0``.
        agent_rows = await (await conn.execute(
            """
            SELECT kb.id AS kb_id, COUNT(DISTINCT a.id) AS agent_count
            FROM knowledge_bases kb
            LEFT JOIN agents a
              ON a.workspace_id = kb.workspace_id
              AND a.status = 'active'
              AND kb.status = 'active'
              AND (a.allowed_kb_ids IS NULL OR kb.id = ANY(a.allowed_kb_ids))
            WHERE kb.id = ANY(%s::uuid[])
            GROUP BY kb.id
            """,
            (kb_ids,),
        )).fetchall()
        for r in agent_rows:
            kb_id_str = str(r[0])
            if kb_id_str in stats_by_kb:
                stats_by_kb[kb_id_str]["agent_count"] = int(r[1] or 0)

    return stats_by_kb


@router.get("/workspaces/{workspace_id}/knowledge-bases", response_model=List[KnowledgeBaseResponse])
async def list_knowledge_bases(
    workspace_id: str,
    include_archived: bool = False,
    current_user: dict = Depends(get_current_user)
):
    """List knowledge bases in a workspace with per-KB aggregated stats.

    Stats fields (document_count, ready/pending/failed counts, chunk_count,
    total_size_bytes, agent_count) are computed via ``_aggregate_kb_stats``
    — three batched aggregation queries on the same connection.
    """
    if not await permission_service.can_access_workspace(current_user["id"], workspace_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access to this workspace"
        )

    knowledge_bases = await permission_service.get_user_allowed_knowledge_bases(
        current_user["id"], workspace_id, include_archived=include_archived
    )

    if not knowledge_bases:
        return []

    kb_ids = [kb["id"] for kb in knowledge_bases]
    stats_by_kb = await _aggregate_kb_stats(kb_ids)

    return [
        KnowledgeBaseResponse(
            id=kb["id"],
            workspace_id=workspace_id,
            name=kb["name"],
            description=kb["description"],
            status=kb["status"],
            role=kb["role"],
            created_at=kb["created_at"],
            updated_at=kb.get("updated_at"),
            **stats_by_kb.get(kb["id"], _EMPTY_KB_STATS),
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
            RETURNING id, workspace_id, name, description, status, created_at, updated_at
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
        created_at=row[5],
        updated_at=row[6],
    )


@router.get("/{knowledge_base_id}", response_model=KnowledgeBaseResponse)
async def get_knowledge_base(
    knowledge_base_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Get a knowledge base by ID, including aggregation stats.

    On direct refresh of /knowledge/:kbId the frontend has no list cache to
    fall back on, so this endpoint must return the same stats the list does
    — otherwise the detail page renders empty pill counts.

    Resolution order matters: fetch the row FIRST so a missing KB returns 404
    rather than 403. Returning 403 for a nonexistent id leaks the fact that
    the id is well-formed and not in this user's accessible set, and on the
    frontend the two cases (no access vs. no such KB) need to render
    different copy.
    """
    async with pool.connection() as conn:
        result = await conn.execute(
            """
            SELECT kb.id, kb.workspace_id, kb.name, kb.description, kb.status, kb.created_at, kb.updated_at
            FROM knowledge_bases kb
            WHERE kb.id = %s
            """,
            (knowledge_base_id,)
        )
        row = await result.fetchone()

    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Knowledge base not found"
        )

    # Get user role (only meaningful if the row exists; otherwise 404 above)
    role = await permission_service.get_user_knowledge_base_role(
        current_user["id"], knowledge_base_id
    )
    if role is None:
        # Row exists but the user has no membership → 403. The frontend uses
        # this to show a "no access" empty state distinct from "not found".
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No access to this knowledge base"
        )

    stats_by_kb = await _aggregate_kb_stats([knowledge_base_id])
    return KnowledgeBaseResponse(
        id=str(row[0]),
        workspace_id=str(row[1]),
        name=row[2],
        description=row[3],
        status=row[4],
        role=role,
        created_at=row[5],
        updated_at=row[6],
        **stats_by_kb.get(knowledge_base_id, _EMPTY_KB_STATS),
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
            RETURNING id, workspace_id, name, description, status, created_at, updated_at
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
        created_at=row[5],
        updated_at=row[6],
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