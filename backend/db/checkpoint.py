from langgraph.checkpoint.postgres import PostgresSaver
from db.config import db_config

# 获取连接字符串
DB_URI = db_config.DATABASE_URL

from db.connection import pool 

def get_checkpointer():
    
    checkpointer = PostgresSaver(pool)
    
    checkpointer.setup()
    
    return checkpointer