"""API v1 router"""
from fastapi import APIRouter

from api.v1 import auth, workspaces, knowledge_bases, documents

router = APIRouter(prefix="")

router.include_router(auth.router)
router.include_router(workspaces.router)
router.include_router(knowledge_bases.router)
router.include_router(documents.router)