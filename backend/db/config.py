# app/db/config.py
import os
from dotenv import load_dotenv

# 1. 加载 .env 文件中的环境变量
load_dotenv()

class DBConfig:
    # 2. 从环境变量读取，并提供默认值以防止程序崩溃
    POSTGRES_USER = os.getenv("POSTGRES_USER", "postgres")
    POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD", "your_password")
    POSTGRES_HOST = os.getenv("POSTGRES_HOST", "127.0.0.1")
    POSTGRES_PORT = os.getenv("POSTGRES_PORT", "5432")
    POSTGRES_DB = os.getenv("POSTGRES_DB", "chat_agent_db")

    # 3. 构造数据库连接字符串 (SQLAlchemy 和 LangGraph 都需要这种格式)
    @property
    def DATABASE_URL(self) -> str:
        # 格式: postgresql://user:password@host:port/dbname
        return (
            f"postgresql://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}@"
            f"{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    # 4. 可选：数据库连接池设置
    POOL_SIZE = int(os.getenv("DB_POOL_SIZE", "10"))
    MAX_OVERFLOW = int(os.getenv("DB_MAX_OVERFLOW", "20"))

# 实例化，方便在其他地方直接 import db_config
db_config = DBConfig()