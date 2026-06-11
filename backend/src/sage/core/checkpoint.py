from langgraph.checkpoint.postgres import PostgresSaver
from sage.core.settings import settings

# 获取连接字符串
DB_URI = settings.database_url

from sage.core.database import pool 

def get_checkpointer():
    
    checkpointer = PostgresSaver(pool)
    
    checkpointer.setup()
    
    return checkpointer