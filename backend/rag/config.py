"""
RAG 配置
"""
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()


class RAGConfig:
    """RAG 系统配置"""

    # 文本分块参数
    CHUNK_SIZE = int(os.getenv("RAG_CHUNK_SIZE", "500"))
    CHUNK_OVERLAP = int(os.getenv("RAG_CHUNK_OVERLAP", "50"))

    # Embedding 配置（复用现有的）
    EMBEDDING_API_KEY = os.getenv("EMBEDDING_API_KEY")
    EMBEDDING_BASE_URL = os.getenv("EMBEDDING_BASE_URL")
    EMBEDDING_MODEL_ID = os.getenv("EMBEDDING_MODEL_ID")
    EMBEDDING_DIMS = int(os.getenv("EMBEDDING_DIMS", "1024"))

    # 文件存储路径
    STORAGE_DIR = Path(__file__).parent / "storage"
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)

    # 文件大小限制（字节）
    MAX_FILE_SIZE = 50 * 1024 * 1024  # 50MB

    # 批量处理大小
    BATCH_SIZE = int(os.getenv("RAG_BATCH_SIZE", "100"))

    # 检索参数
    DEFAULT_TOP_K = int(os.getenv("RAG_DEFAULT_TOP_K", "5"))


rag_config = RAGConfig()