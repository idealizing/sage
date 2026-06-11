from pydantic import BaseModel, Field

class ChatRequest(BaseModel):
    # 用户输入的消息，可能包含文字和 URL
    message: str = Field(..., description="用户消息内容，图片URL可直接拼在文本中")
    
    # 会话 ID，用于 LangGraph 记忆
    session_id: str = Field(..., description="用于区分不同会话的 ID")

class ChatResponse(BaseModel):
    # AI 的回复内容
    answer: str
    # 状态码或标识
    status: str = "success"