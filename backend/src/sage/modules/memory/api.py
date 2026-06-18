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
    from sage.modules.memory.forget_engine import is_active

    store = get_store()
    namespace = _user_ns(current_user["id"])

    # 1. 获取所有记忆 + 防御性 lifecycle 过滤
    # rc.2 invariant #1:即使 forgotten 记忆的 store_vectors 行已被硬删,
    # 若有遗留(transition 时 vector 删除失败 + 未触达自愈)仍可能出现在
    # 这里。可视化只展示 active —— 保持与列表 / 检索一致的视图。
    raw_memories = await store.asearch(namespace, limit=1000)
    memories = [m for m in raw_memories if is_active(m.value or {})]

    if not memories:
        return VisualizationResponse(
            points=[],
            clusters=[],
            stats={"total": 0, "clustered": 0, "noise": 0}
        )

    if len(memories) < 3:
        raise HTTPException(400, "记忆数量不足（至少需要3条）")

    # 2. 获取向量(配对返回:memories 与 vectors 同步过滤)。
    # rc.2 修复:新 helper 保证 memories[i] 与 vectors[i] 严格对应,
    # 即便部分记忆缺 vector 也不会下标错位。
    memories, vectors = await _get_memory_vector_pairs(memories, namespace)

    if vectors is None or len(vectors) == 0:
        raise HTTPException(400, "向量数据不存在，请检查是否启用了 Embedding")

    if len(memories) < 3:
        raise HTTPException(400, "可用向量记忆数量不足（至少需要3条）")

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
    """获取记忆统计信息(legacy /memory-viz/stats,保留路径兼容前端)。

    rc.2 收口:复用 ``MemoryService.stats()``,**不再直接扫 store**。
    这样:
    - forgotten 记忆不会被错误计入(原实现把所有 store 行都计入)
    - lazy transition 在统计扫描时被触发(与 /memories/stats 一致)
    - 返回 shape 与 /memories/stats 一致(``active_total`` /
      ``forgotten_total`` / ``pinned_count`` 拆分),前端可以放心二选一
      渐进迁移到新接口

    现有调用方应迁移到 ``/api/v1/memories/stats``。本端点保留是
    backwards-compat shim,等前端完全迁移后可下线。
    """
    from sage.modules.knowledge.services.principal import Principal
    from sage.modules.memory.memory_service import memory_service

    return await memory_service.stats(
        principal=Principal.user(current_user["id"], source="web")
    )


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

# rc.2:legacy ``_delete_vector(store, memory_key)`` 已删除。
# 历史上它用 side-channel ``psycopg.AsyncConnection.connect`` + 不带 prefix
# 的 SQL ``DELETE FROM store_vectors WHERE key = %s``,绕过了共享池且有
# 跨 namespace 误删风险。所有 vector 删除现在统一走
# ``MemoryService._delete_vector(ns, key)`` —— 它带 ``(prefix, key)``
# 复合条件 + 共享 ``pool.connection()``,语义安全。


async def _get_memory_vector_pairs(memories, namespace) -> tuple[list, np.ndarray | None]:
    """按 (prefix, key) 查询向量,返回配对的 (memories, vectors)。

    rc.2 修复(原 ``_get_vectors`` 有两个问题):
    1. **下标错位**:旧实现先按 memories 顺序取出 vectors(含 None),
       再 filter 掉 None,结果 ``vectors[i]`` 不再对应 ``memories[i]``。
       下游 ``points_2d[i]`` 配回 ``memories[i]`` 时位移,可视化标错点。
    2. **跨 namespace 风险**:旧 SQL ``WHERE key IN (%s,...)`` 不带 prefix,
       不同用户的同名 key(理论上 UUID4 不冲突,但代码不严谨)会一并取出。

    实现:
    - 用 ``pool.connection()`` 共享连接池(替代 side-channel 单连)
    - SQL ``WHERE prefix = %s AND key = ANY(%s)`` 严格按 namespace 限定
    - 返回 ``(matched_memories, vectors_array)`` 配对,过滤掉无 vector 的
      记忆,memories 同步剔除

    Args:
        memories: 来自 ``store.asearch`` 的 Item 列表
        namespace: 记忆的 namespace 元组(``("memories","user",uid)``)

    Returns:
        ``(filtered_memories, vectors)``;无可用 vector 时返 ``([], None)``。
    """
    from sage.core.database import pool

    if not memories:
        return [], None

    prefix = ".".join(namespace)
    keys = [m.key for m in memories]

    try:
        async with pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    "SELECT key, embedding FROM store_vectors "
                    "WHERE prefix = %s AND key = ANY(%s)",
                    (prefix, keys),
                )
                rows = await cur.fetchall()

        key_to_vector: dict[str, list[float]] = {}
        for key, embedding in rows:
            if embedding is None:
                continue
            try:
                if isinstance(embedding, str):
                    # pgvector 字符串格式: "[x,y,z]" / "<x,y,z>" / "{x,y,z}"
                    s = embedding.strip()
                    for left, right in (("[", "]"), ("<", ">"), ("{", "}")):
                        if s.startswith(left) and s.endswith(right):
                            s = s[1:-1]
                            break
                    parsed = [float(x.strip()) for x in s.split(",") if x.strip()]
                    if parsed:
                        key_to_vector[key] = parsed
                elif isinstance(embedding, (list, np.ndarray)):
                    key_to_vector[key] = list(embedding)
                elif hasattr(embedding, "__iter__"):
                    # psycopg 的 Vector 类型
                    key_to_vector[key] = list(embedding)
            except Exception as e:
                logger.warning(
                    "Failed to parse vector (prefix=%s key=%s): %s",
                    prefix, key, e,
                )
    except Exception as e:
        logger.warning("Failed to get vectors (prefix=%s): %s", prefix, e)
        return [], None

    # 关键:memories 与 vectors **同步**过滤,保持下标对应
    matched_memories = []
    vectors = []
    for m in memories:
        v = key_to_vector.get(m.key)
        if v is None:
            continue
        matched_memories.append(m)
        vectors.append(v)

    if not vectors:
        return [], None
    return matched_memories, np.array(vectors, dtype=np.float32)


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
    from sage.modules.memory.forget_engine import is_active

    store = get_store()
    namespace = _user_ns(current_user["id"])

    # 1. 获取所有记忆 + 防御性 lifecycle 过滤(rc.2 invariant #1)
    raw_memories = await store.asearch(namespace, limit=1000)
    memories = [m for m in raw_memories if is_active(m.value or {})]

    if not memories:
        return GraphResponse(
            nodes=[],
            edges=[],
            clusters=[],
            stats={"total": 0, "edges": 0}
        )

    if len(memories) < 3:
        raise HTTPException(400, "记忆数量不足（至少需要3条）")

    # 2. 获取向量(rc.2 配对返回,保证 memories/vectors 下标一致)
    memories, vectors = await _get_memory_vector_pairs(memories, namespace)

    if vectors is None or len(vectors) == 0:
        raise HTTPException(400, "向量数据不存在，请检查是否启用了 Embedding")

    if len(memories) < 3:
        raise HTTPException(400, "可用向量记忆数量不足（至少需要3条）")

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
