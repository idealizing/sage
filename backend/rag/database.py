"""
RAG 向量存储 - PostgreSQL + pgvector
"""
import json
import uuid
from typing import List, Dict, Any, Optional
from datetime import datetime
from db.connection import pool
from rag.embedding import embedding_service
from rag.config import rag_config


class VectorStore:
    """向量存储类"""

    # ==================== 知识库管理 ====================

    async def create_collection(
        self,
        name: str,
        description: str = ""
    ) -> Dict[str, Any]:
        """创建知识库"""
        async with pool.connection() as conn:
            result = await conn.execute(
                """
                INSERT INTO rag_collections (name, description)
                VALUES (%s, %s)
                RETURNING id, name, description, created_at, updated_at
                """,
                (name, description)
            )
            row = await result.fetchone()
            return {
                "id": str(row[0]),
                "name": row[1],
                "description": row[2],
                "created_at": row[3].isoformat() if row[3] else None,
                "updated_at": row[4].isoformat() if row[4] else None
            }

    async def list_collections(self) -> List[Dict[str, Any]]:
        """列出所有知识库"""
        async with pool.connection() as conn:
            result = await conn.execute(
                """
                SELECT c.id, c.name, c.description, c.created_at, c.updated_at,
                       COUNT(D.id) as document_count,
                       SUM(D.chunk_count) as chunk_count
                FROM rag_collections c
                LEFT JOIN rag_documents D ON D.collection_id = c.id
                GROUP BY c.id
                ORDER BY c.created_at DESC
                """
            )
            rows = await result.fetchall()
            return [
                {
                    "id": str(row[0]),
                    "name": row[1],
                    "description": row[2],
                    "created_at": row[3].isoformat() if row[3] else None,
                    "updated_at": row[4].isoformat() if row[4] else None,
                    "document_count": row[5] or 0,
                    "chunk_count": row[6] or 0
                }
                for row in rows
            ]

    async def get_collection(self, collection_id: str) -> Optional[Dict[str, Any]]:
        """获取单个知识库"""
        async with pool.connection() as conn:
            result = await conn.execute(
                """
                SELECT id, name, description, created_at, updated_at
                FROM rag_collections WHERE id = %s
                """,
                (collection_id,)
            )
            row = await result.fetchone()
            if not row:
                return None
            return {
                "id": str(row[0]),
                "name": row[1],
                "description": row[2],
                "created_at": row[3].isoformat() if row[3] else None,
                "updated_at": row[4].isoformat() if row[4] else None
            }

    async def delete_collection(self, collection_id: str) -> bool:
        """删除知识库（级联删除文档和向量）"""
        async with pool.connection() as conn:
            await conn.execute(
                "DELETE FROM rag_collections WHERE id = %s",
                (collection_id,)
            )
            return True

    # ==================== 文档管理 ====================

    async def add_document(
        self,
        collection_id: str,
        filename: str,
        file_type: str,
        file_path: str,
        content: str,
        chunks: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """添加文档（自动向量化）"""
        async with pool.connection() as conn:
            # 提取所有 chunk 的内容
            chunk_texts = [c["content"] for c in chunks]

            # 批量向量化
            print(f"🔄 正在向量化 {len(chunk_texts)} 个文本片段...")
            embeddings = await embedding_service.embed_texts(chunk_texts)

            # 插入文档记录
            doc_result = await conn.execute(
                """
                INSERT INTO rag_documents (collection_id, filename, file_type, file_path, content, chunk_count)
                VALUES (%s, %s, %s, %s, %s, %s)
                RETURNING id, collection_id, filename, file_type, file_path, chunk_count, created_at
                """,
                (collection_id, filename, file_type, file_path, content, len(chunks))
            )
            doc_row = await doc_result.fetchone()
            document_id = doc_row[0]

            # 批量插入向量片段
            for i, chunk in enumerate(chunks):
                embedding_vec = embedding_service.vector_to_db_format(embeddings[i])
                metadata = json.dumps({
                    "filename": filename,
                    "chunk_index": i,
                    "source": "document"
                })
                await conn.execute(
                    """
                    INSERT INTO rag_chunks (document_id, chunk_index, content, embedding, metadata)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (document_id, i, chunk["content"], embedding_vec, metadata)
                )

            # 更新知识库时间
            await conn.execute(
                "UPDATE rag_collections SET updated_at = NOW() WHERE id = %s",
                (collection_id,)
            )

            print(f"✅ 文档 {filename} 已添加，共 {len(chunks)} 个向量片段")

            return {
                "id": str(document_id),
                "collection_id": str(collection_id),
                "filename": filename,
                "file_type": file_type,
                "file_path": file_path,
                "chunk_count": len(chunks),
                "created_at": doc_row[6].isoformat() if doc_row[6] else None
            }

    async def list_documents(self, collection_id: str) -> List[Dict[str, Any]]:
        """列出知识库中的文档"""
        async with pool.connection() as conn:
            result = await conn.execute(
                """
                SELECT id, collection_id, filename, file_type, file_path, chunk_count, created_at
                FROM rag_documents
                WHERE collection_id = %s
                ORDER BY created_at DESC
                """,
                (collection_id,)
            )
            rows = await result.fetchall()
            return [
                {
                    "id": str(row[0]),
                    "collection_id": str(row[1]),
                    "filename": row[2],
                    "file_type": row[3],
                    "file_path": row[4],
                    "chunk_count": row[5],
                    "created_at": row[6].isoformat() if row[6] else None
                }
                for row in rows
            ]

    async def get_document(self, document_id: str) -> Optional[Dict[str, Any]]:
        """获取单个文档"""
        async with pool.connection() as conn:
            result = await conn.execute(
                """
                SELECT id, collection_id, filename, file_type, file_path, content, chunk_count, created_at
                FROM rag_documents WHERE id = %s
                """,
                (document_id,)
            )
            row = await result.fetchone()
            if not row:
                return None
            return {
                "id": str(row[0]),
                "collection_id": str(row[1]),
                "filename": row[2],
                "file_type": row[3],
                "file_path": row[4],
                "content": row[5],
                "chunk_count": row[6],
                "created_at": row[7].isoformat() if row[7] else None
            }

    async def delete_document(self, document_id: str) -> bool:
        """删除文档"""
        async with pool.connection() as conn:
            # 先获取 collection_id 以更新知识库时间
            doc = await self.get_document(document_id)
            if doc:
                await conn.execute(
                    "DELETE FROM rag_documents WHERE id = %s",
                    (document_id,)
                )
                # 更新知识库时间
                await conn.execute(
                    "UPDATE rag_collections SET updated_at = NOW() WHERE id = %s",
                    (doc["collection_id"],)
                )
                return True
            return False

    # ==================== 向量检索 ====================

    async def search(
        self,
        query: str,
        collection_id: Optional[str] = None,
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """语义检索"""
        # 将查询向量化
        query_embedding = await embedding_service.embed_query(query)
        query_vec = embedding_service.vector_to_db_format(query_embedding)

        async with pool.connection() as conn:
            if collection_id:
                # 在指定知识库中搜索
                result = await conn.execute(
                    """
                    SELECT c.content, c.metadata, c.chunk_index,
                           d.filename, d.file_type,
                           1 - (c.embedding <=> %s::vector) as similarity
                    FROM rag_chunks c
                    JOIN rag_documents d ON d.id = c.document_id
                    WHERE d.collection_id = %s
                    ORDER BY c.embedding <=> %s::vector
                    LIMIT %s
                    """,
                    (query_vec, collection_id, query_vec, top_k)
                )
            else:
                # 在所有知识库中搜索
                result = await conn.execute(
                    """
                    SELECT c.content, c.metadata, c.chunk_index,
                           d.filename, d.file_type,
                           1 - (c.embedding <=> %s::vector) as similarity
                    FROM rag_chunks c
                    JOIN rag_documents d ON d.id = c.document_id
                    ORDER BY c.embedding <=> %s::vector
                    LIMIT %s
                    """,
                    (query_vec, query_vec, top_k)
                )

            rows = await result.fetchall()
            return [
                {
                    "content": row[0],
                    "metadata": row[1] if isinstance(row[1], dict) else json.loads(row[1]) if row[1] else {},
                    "chunk_index": row[2],
                    "filename": row[3],
                    "file_type": row[4],
                    "similarity": round(row[5], 4)
                }
                for row in rows
            ]

    async def search_by_collection_name(
        self,
        query: str,
        collection_name: str,
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """按知识库名称搜索"""
        # 先获取知识库 ID
        async with pool.connection() as conn:
            result = await conn.execute(
                "SELECT id FROM rag_collections WHERE name = %s",
                (collection_name,)
            )
            row = await result.fetchone()
            if not row:
                return []

            collection_id = str(row[0])
            return await self.search(query, collection_id, top_k)


# 全局实例
vector_store = VectorStore()