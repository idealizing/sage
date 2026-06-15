"""
记忆可视化 API
- 降维 (PCA / UMAP / t-SNE)
- 聚类 (HDBSCAN / K-Means)
- 散点图数据导出
"""
import logging
from fastapi import APIRouter, Query, HTTPException, Depends
from typing import Literal
from pydantic import BaseModel
from datetime import datetime
import numpy as np
from sage.modules.auth import get_current_user

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/memory-viz", tags=["记忆可视化"])


# ==================== 数据结构 ====================

class MemoryPoint(BaseModel):
    """单个记忆点"""
    x: float
    y: float
    cluster: int
    memory_key: str
    content: str
    type: str
    confidence: float
    created_at: str
    keyword: str = ""  # 提取的关键词标签


class ClusterInfo(BaseModel):
    """聚类信息"""
    id: int
    label: str
    count: int
    color: str
    keywords: list[str] = []


class VisualizationResponse(BaseModel):
    """可视化响应"""
    points: list[MemoryPoint]
    clusters: list[ClusterInfo]
    stats: dict


class MemoryEdge(BaseModel):
    """记忆间关系（相似度连线）"""
    source: str  # memory_key
    target: str
    similarity: float  # 相似度 0-1


class GraphResponse(BaseModel):
    """图谱响应"""
    nodes: list[MemoryPoint]
    edges: list[MemoryEdge]
    clusters: list[ClusterInfo]
    stats: dict


# ==================== 降维模块 ====================

def reduce_pca(vectors: np.ndarray) -> np.ndarray:
    """PCA 降维"""
    from sklearn.decomposition import PCA
    pca = PCA(n_components=2)
    points = pca.fit_transform(vectors)
    return normalize_points(points)


def reduce_umap(vectors: np.ndarray, n_neighbors: int = 15, min_dist: float = 0.1) -> np.ndarray:
    """UMAP 降维"""
    try:
        import umap
    except ImportError:
        raise ImportError("请安装 umap-learn: pip install umap-learn")

    n_neighbors = min(n_neighbors, len(vectors) - 1)
    reducer = umap.UMAP(
        n_components=2,
        n_neighbors=max(2, n_neighbors),
        min_dist=min_dist,
        metric="cosine",
        random_state=42
    )
    points = reducer.fit_transform(vectors)
    return normalize_points(points)


def reduce_tsne(vectors: np.ndarray) -> np.ndarray:
    """t-SNE 降维"""
    from sklearn.manifold import TSNE
    perplexity = min(30, max(5, len(vectors) // 3))
    tsne = TSNE(n_components=2, perplexity=perplexity, metric="cosine", random_state=42)
    points = tsne.fit_transform(vectors)
    return normalize_points(points)


def normalize_points(points: np.ndarray) -> np.ndarray:
    """归一化到 [0, 1] 范围"""
    min_val = points.min(axis=0)
    max_val = points.max(axis=0)
    return (points - min_val) / (max_val - min_val + 1e-8)


# ==================== 聚类模块 ====================

def cluster_hdbscan(points: np.ndarray, min_cluster_size: int = 3) -> tuple:
    """HDBSCAN 聚类"""
    try:
        import hdbscan
    except ImportError:
        raise ImportError("请安装 hdbscan: pip install hdbscan")

    min_size = max(2, min_cluster_size)
    clusterer = hdbscan.HDBSCAN(
        min_cluster_size=min_size,
        min_samples=max(1, min_size // 2),
        metric="euclidean"
    )
    labels = clusterer.fit_predict(points)
    n_clusters = len(set(labels)) - (1 if -1 in labels else 0)
    noise_points = int(np.sum(labels == -1))

    return labels, n_clusters, noise_points


def cluster_kmeans(points: np.ndarray, n_clusters: int | None = None) -> tuple:
    """K-Means 聚类"""
    from sklearn.cluster import KMeans
    from sklearn.metrics import silhouette_score

    if n_clusters is None:
        # 自动确定最佳 K
        n_clusters = estimate_best_k(points)

    n_clusters = max(2, min(n_clusters, len(points)))
    clusterer = KMeans(n_clusters=n_clusters, random_state=42, n_init=10)
    labels = clusterer.fit_predict(points)

    return labels, n_clusters, 0


def estimate_best_k(points: np.ndarray, max_k: int = 10) -> int:
    """使用轮廓系数估计最佳聚类数"""
    from sklearn.cluster import KMeans
    from sklearn.metrics import silhouette_score

    if len(points) < 5:
        return 2

    best_k = 2
    best_score = -1

    max_k = min(max_k, len(points) - 1)

    for k in range(2, max_k + 1):
        kmeans = KMeans(n_clusters=k, random_state=42, n_init=10)
        labels = kmeans.fit_predict(points)

        if len(set(labels)) > 1:
            score = silhouette_score(points, labels)
            if score > best_score:
                best_score = score
                best_k = k

    return best_k


# ==================== API 端点 ====================

def _user_ns(user_id: str):
    """构建用户隔离的记忆命名空间"""
    return ("memories", "user", user_id)

@router.get("/visualize", response_model=VisualizationResponse)
async def get_visualization(
    method: Literal["pca", "umap", "tsne"] = Query(default="pca", description="降维方法"),
    cluster_method: Literal["hdbscan", "kmeans"] = Query(default="kmeans", description="聚类方法"),
    min_cluster_size: int = Query(default=3, ge=2, description="最小聚类大小"),
    n_clusters: int | None = Query(default=None, description="K-Means 聚类数（null 自动确定）"),
    current_user: dict = Depends(get_current_user)
):
    """
    获取记忆可视化数据

    - method: 降维方法 (pca最快, umap效果好, tsne适合小数据)
    - cluster_method: 聚类方法 (hdbscan自动, kmeans需指定)
    - min_cluster_size: HDBSCAN 最小聚类大小
    - n_clusters: K-Means 聚类数
    """
    from sage.modules.memory.store import get_store

    store = get_store()
    namespace = _user_ns(current_user["id"])

    # 1. 获取所有记忆
    memories = await store.asearch(namespace, limit=1000)

    if not memories:
        return VisualizationResponse(
            points=[],
            clusters=[],
            stats={"total": 0, "clustered": 0, "noise": 0}
        )

    if len(memories) < 3:
        raise HTTPException(400, "记忆数量不足（至少需要3条）")

    # 2. 获取向量（从 store_vectors 表）
    vectors = await _get_vectors(store, memories)

    if vectors is None or len(vectors) == 0:
        raise HTTPException(400, "向量数据不存在，请检查是否启用了 Embedding")

    vectors = np.array(vectors)

    # 3. 降维
    try:
        if method == "pca":
            points_2d = reduce_pca(vectors)
        elif method == "umap":
            points_2d = reduce_umap(vectors)
        else:  # tsne
            points_2d = reduce_tsne(vectors)
    except ImportError as e:
        raise HTTPException(500, str(e))

    # 4. 聚类
    try:
        if cluster_method == "hdbscan":
            labels, n_clusters, noise_points = cluster_hdbscan(points_2d, min_cluster_size)
        else:  # kmeans
            labels, n_clusters, noise_points = cluster_kmeans(points_2d, n_clusters)
    except ImportError as e:
        raise HTTPException(500, str(e))

    # 5. 生成聚类颜色
    colors = _generate_colors(n_clusters)

    # 6. 组装结果
    points = []
    for i, m in enumerate(memories):
        points.append(MemoryPoint(
            x=float(points_2d[i, 0]),
            y=float(points_2d[i, 1]),
            cluster=int(labels[i]),
            memory_key=m.key,
            content=m.value.get("content", "")[:100],
            type=m.value.get("type", "unknown"),
            confidence=m.value.get("confidence", 0.8),
            created_at=m.value.get("created_at", "")[:19]
        ))

    # 7. 聚类信息
    clusters = []
    for cluster_id in range(n_clusters):
        count = int(np.sum(labels == cluster_id))

        # 提取聚类关键词（取该聚类中最常见的类型）
        cluster_memories = [m.value for i, m in enumerate(memories) if labels[i] == cluster_id]
        types = [m.get("type", "unknown") for m in cluster_memories]
        most_common_type = max(set(types), key=types.count) if types else "unknown"

        clusters.append(ClusterInfo(
            id=cluster_id,
            label=f"{most_common_type} ({count})",
            count=count,
            color=colors[cluster_id % len(colors)]
        ))

    # 添加噪声点聚类
    if noise_points > 0:
        clusters.append(ClusterInfo(
            id=-1,
            label=f"未分类 ({noise_points})",
            count=noise_points,
            color="#999999"
        ))

    return VisualizationResponse(
        points=points,
        clusters=clusters,
        stats={
            "total": len(memories),
            "clustered": len(memories) - noise_points,
            "noise": noise_points,
            "n_clusters": n_clusters,
            "method": method,
            "cluster_method": cluster_method
        }
    )


@router.get("/stats")
async def get_memory_stats(current_user: dict = Depends(get_current_user)):
    """获取记忆统计信息"""
    from sage.modules.memory.store import get_store

    store = get_store()
    memories = await store.asearch(_user_ns(current_user["id"]), limit=1000)

    if not memories:
        return {"total": 0, "types": {}, "oldest": None, "newest": None}

    # 按类型统计
    type_counts = {}
    for m in memories:
        t = m.value.get("type", "unknown")
        type_counts[t] = type_counts.get(t, 0) + 1

    # 时间范围
    timestamps = [m.value.get("created_at", "") for m in memories if m.value.get("created_at")]
    timestamps.sort()

    return {
        "total": len(memories),
        "types": type_counts,
        "oldest": timestamps[0] if timestamps else None,
        "newest": timestamps[-1] if timestamps else None
    }


@router.delete("/memories/{memory_key:path}")
async def delete_memory(
    memory_key: str,
    current_user: dict = Depends(get_current_user)
):
    """删除指定记忆 (legacy path).

    Delegates to ``MemoryService.delete`` so the vector-row cleanup stays
    in one place — the previous inline ``_delete_vector`` opened a
    side-channel psycopg connection that bypassed the shared pool and
    audit log. New callers should use ``DELETE /api/v1/memories/{key}``
    instead; this endpoint is kept as a backwards-compatible shim until
    the frontend is migrated.
    """
    import urllib.parse
    from sage.modules.knowledge.services.principal import Principal
    from sage.modules.memory.memory_service import memory_service

    decoded_key = urllib.parse.unquote(memory_key)

    try:
        await memory_service.delete(
            decoded_key,
            principal=Principal.user(current_user["id"], source="web"),
        )
        return {"success": True, "message": f"Memory '{decoded_key}' deleted"}
    except Exception as e:
        raise HTTPException(500, f"删除失败: {str(e)}")


# ==================== 辅助函数 ====================

async def _delete_vector(store, memory_key: str):
    """删除向量数据"""
    import psycopg
    from sage.core.settings import settings

    try:
        conn = await psycopg.AsyncConnection.connect(settings.database_url)

        async with conn.cursor() as cur:
            await cur.execute("DELETE FROM store_vectors WHERE key = %s", (memory_key,))
            await conn.commit()

        await conn.close()
    except Exception as e:
        logger.warning("Failed to delete vector: %s", e)


async def _get_vectors(store, memories) -> np.ndarray | None:
    """从数据库获取向量数据"""
    import psycopg
    from sage.core.settings import settings

    try:
        conn = await psycopg.AsyncConnection.connect(settings.database_url)

        # 构建查询：获取所有记忆的向量
        keys = [m.key for m in memories]
        if not keys:
            return None

        placeholders = ",".join(["%s"] * len(keys))

        async with conn.cursor() as cur:
            await cur.execute(f"""
                SELECT key, embedding FROM store_vectors
                WHERE key IN ({placeholders})
            """, keys)

            rows = await cur.fetchall()

            # 按 memories 顺序排列向量
            key_to_vector = {}
            for row in rows:
                key = row[0]
                embedding = row[1]

                # 解析向量数据（pgvector 存储为字符串格式）
                if embedding is not None:
                    try:
                        if isinstance(embedding, str):
                            # pgvector 可能返回多种格式: "[x,y,z]" 或 "x,y,z" 或 "<x,y,z>"
                            embedding_str = embedding.strip()
                            # 移除任何包围的括号/尖括号
                            for bracket_pair in [("[", "]"), ("<", ">"), ("{", "}")]:
                                if embedding_str.startswith(bracket_pair[0]) and embedding_str.endswith(bracket_pair[1]):
                                    embedding_str = embedding_str[1:-1]
                                    break
                            # 分割并转换为 float
                            vector = [float(x.strip()) for x in embedding_str.split(",") if x.strip()]
                            key_to_vector[key] = vector
                        elif isinstance(embedding, (list, np.ndarray)):
                            key_to_vector[key] = list(embedding)
                        elif hasattr(embedding, '__iter__'):
                            # 可能是 psycopg 的 Vector 类型
                            key_to_vector[key] = list(embedding)
                    except Exception as e:
                        logger.warning("Failed to parse vector (key=%s): %s, embedding type: %s",
                                       key, e, type(embedding))

            # 按顺序获取向量
            vectors = [key_to_vector.get(m.key) for m in memories]
            vectors = [v for v in vectors if v is not None]

        await conn.close()

        if not vectors:
            return None

        return np.array(vectors, dtype=np.float32)

    except Exception as e:
        logger.warning("Failed to get vectors: %s", e)
        return None


def _generate_colors(n: int) -> list[str]:
    """生成 n 个区分度高的颜色"""
    base_colors = [
        "#5470c6",  # 蓝
        "#91cc75",  # 绿
        "#fac858",  # 黄
        "#ee6666",  # 红
        "#73c0de",  # 青
        "#3ba272",  # 深绿
        "#fc8452",  # 橙
        "#9a60b4",  # 紫
        "#ea7ccc",  # 粉
        "#48b8d0",  # 蓝绿
    ]

    colors = []
    for i in range(n):
        colors.append(base_colors[i % len(base_colors)])

    return colors


def _extract_keyword(content: str, memory_type: str, max_length: int = 6) -> str:
    """
    从记忆内容中提取关键词标签
    策略：去除常见前缀，取核心信息
    """
    if not content:
        return ""

    # 常见前缀词（用户/系统描述开头）
    prefixes = [
        "用户是", "用户是一名", "用户是一名软件工程师", "用户正在", "用户希望", "用户想要", "用户偏好", "用户喜欢",
        "用户正在开发", "用户对", "用户周末", "用户"
    ]

    text = content
    for prefix in prefixes:
        if text.startswith(prefix):
            text = text[len(prefix):]
            break

    # 去除动词前缀
    verb_prefixes = ["喜欢", "偏好", "希望", "正在", "想要", "使用", "一名"]
    for vp in verb_prefixes:
        if text.startswith(vp):
            text = text[len(vp):]
            break

    # 清理空白
    text = text.strip()

    # 针对不同类型的优化
    if memory_type == "entity":
        # 实体类型：直接显示身份
        if "软件工程师" in content:
            return "软件工程师"
        elif "工程师" in content:
            return "工程师"
    elif memory_type == "preference":
        # 偏好类型：提取核心偏好词
        keywords = ["Python", "VS Code", "IDE", "爬山", "科幻", "深度学习", "AI", "Agent", "阅读", "编程"]
        for kw in keywords:
            if kw in content:
                return kw

    # 截断到最大长度
    if len(text) > max_length:
        text = text[:max_length]

    return text if text else content[:max_length]


def _compute_edges(vectors: np.ndarray, keys: list[str], threshold: float = 0.75, top_k: int = 3) -> list[dict]:
    """
    计算向量相似度，返回相似度超过阈值的边
    限制每个节点最多保留top_k条最相似的边
    """
    from sklearn.metrics.pairwise import cosine_similarity

    sim_matrix = cosine_similarity(vectors)
    n = len(vectors)

    # 为每个节点收集最相似的边
    node_edges = {i: [] for i in range(n)}

    for i in range(n):
        for j in range(i + 1, n):
            sim = float(sim_matrix[i, j])
            if sim >= threshold:
                node_edges[i].append((j, sim))
                node_edges[j].append((i, sim))

    # 每个节点只保留top_k条最相似的边
    for i in range(n):
        node_edges[i].sort(key=lambda x: x[1], reverse=True)
        node_edges[i] = node_edges[i][:top_k]

    # 去重生成最终边列表
    seen = set()
    edges = []
    for i in range(n):
        for j, sim in node_edges[i]:
            edge_key = tuple(sorted([i, j]))
            if edge_key not in seen:
                seen.add(edge_key)
                edges.append({
                    "source": keys[i],
                    "target": keys[j],
                    "similarity": sim
                })

    return edges


@router.get("/graph", response_model=GraphResponse)
async def get_memory_graph(
    similarity_threshold: float = Query(default=0.75, ge=0.0, le=1.0, description="相似度阈值（建议0.75-0.85）"),
    top_k: int = Query(default=3, ge=1, le=10, description="每个节点最多保留的边数"),
    method: Literal["pca", "umap", "tsne"] = Query(default="pca", description="降维方法"),
    cluster_method: Literal["hdbscan", "kmeans"] = Query(default="kmeans", description="聚类方法"),
    n_clusters: int | None = Query(default=None, description="K-Means 聚类数"),
    current_user: dict = Depends(get_current_user)
):
    """
    获取记忆图谱数据（节点+边）

    - similarity_threshold: 相似度阈值，建议0.75-0.85
    - top_k: 每个节点最多保留的边数，避免过度连接
    - method: 降维方法 (pca最快, umap效果好, tsne适合小数据)
    - cluster_method: 聚类方法
    """
    from sage.modules.memory.store import get_store

    store = get_store()
    namespace = _user_ns(current_user["id"])

    # 1. 获取所有记忆
    memories = await store.asearch(namespace, limit=1000)

    if not memories:
        return GraphResponse(
            nodes=[],
            edges=[],
            clusters=[],
            stats={"total": 0, "edges": 0}
        )

    if len(memories) < 3:
        raise HTTPException(400, "记忆数量不足（至少需要3条）")

    # 2. 获取向量
    vectors = await _get_vectors(store, memories)

    if vectors is None or len(vectors) == 0:
        raise HTTPException(400, "向量数据不存在，请检查是否启用了 Embedding")

    vectors = np.array(vectors)
    keys = [m.key for m in memories]

    # 3. 降维
    try:
        if method == "pca":
            points_2d = reduce_pca(vectors)
        elif method == "umap":
            points_2d = reduce_umap(vectors)
        else:
            points_2d = reduce_tsne(vectors)
    except ImportError as e:
        raise HTTPException(500, str(e))

    # 4. 聚类
    try:
        if cluster_method == "hdbscan":
            labels, n_clusters_result, noise_points = cluster_hdbscan(points_2d)
        else:
            labels, n_clusters_result, noise_points = cluster_kmeans(points_2d, n_clusters)
    except ImportError as e:
        raise HTTPException(500, str(e))

    # 5. 计算边（相似度连线）
    edges = _compute_edges(vectors, keys, similarity_threshold)

    # 6. 生成聚类颜色
    colors = _generate_colors(n_clusters_result)

    # 7. 组装节点数据
    nodes = []
    for i, m in enumerate(memories):
        content = m.value.get("content", "")
        # 优先使用存储的keyword，否则动态提取
        keyword = m.value.get("keyword", "") or _extract_keyword(content, m.value.get("type", "unknown"))
        nodes.append(MemoryPoint(
            x=float(points_2d[i, 0]),
            y=float(points_2d[i, 1]),
            cluster=int(labels[i]),
            memory_key=m.key,
            content=content[:150],  # 扩展内容长度用于显示
            type=m.value.get("type", "unknown"),
            confidence=m.value.get("confidence", 0.8),
            created_at=m.value.get("created_at", "")[:19],
            keyword=keyword
        ))

    # 8. 聚类信息
    clusters = []
    for cluster_id in range(n_clusters_result):
        count = int(np.sum(labels == cluster_id))
        cluster_memories = [m.value for i, m in enumerate(memories) if labels[i] == cluster_id]
        types = [m.get("type", "unknown") for m in cluster_memories]
        most_common_type = max(set(types), key=types.count) if types else "unknown"

        clusters.append(ClusterInfo(
            id=cluster_id,
            label=f"{most_common_type} ({count})",
            count=count,
            color=colors[cluster_id % len(colors)]
        ))

    if noise_points > 0:
        clusters.append(ClusterInfo(
            id=-1,
            label=f"未分类 ({noise_points})",
            count=noise_points,
            color="#999999"
        ))

    return GraphResponse(
        nodes=nodes,
        edges=edges,
        clusters=clusters,
        stats={
            "total": len(memories),
            "edges": len(edges),
            "n_clusters": n_clusters_result,
            "similarity_threshold": similarity_threshold
        }
    )
