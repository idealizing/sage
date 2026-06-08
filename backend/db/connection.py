# app/db/connection.py
from psycopg_pool import ConnectionPool ## 同步池
from psycopg_pool import AsyncConnectionPool ##异步连接池

from db.config import db_config

# 核心修正点：确保 kwargs 里的 autocommit 为 True
# pool = ConnectionPool(
#     conninfo=db_config.DATABASE_URL,
#     min_size=1,
#     max_size=10,
#     kwargs={"autocommit": True} 
# )

pool = AsyncConnectionPool(
    conninfo=db_config.DATABASE_URL,
    min_size=1,
    max_size=10,
    kwargs={"autocommit": True},
    open=False
)

# # 建议加一个简单的连接测试
# try:
#     with pool.connection() as conn:
#         print("✅ 数据库物理连接成功！")
# except Exception as e:
#     print(f"❌ 数据库连接失败: {e}")