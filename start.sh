#!/bin/bash
# Sage 启动脚本 - 同时启动后端和 Blog MCP Server

set -e

echo "🚀 启动 Sage 服务..."

# 1. 启动 Blog MCP Server (SSE 模式)
echo "📦 启动 Blog MCP Server..."
cd /data/personal-blog/backend
source .venv/bin/activate
POSTGRES_HOST=172.17.0.1 nohup python3 mcp_server.py --mode sse > /tmp/blog_mcp.log 2>&1 &
MCP_PID=$!
echo "   MCP Server PID: $MCP_PID"

# 等待 MCP Server 启动
sleep 3

# 2. 启动 Sage 后端
echo "🧙 启动 Sage 后端..."
cd /data/sage/backend
nohup uv run uvicorn main:app --host 0.0.0.0 --port 8888 --reload > /tmp/sage.log 2>&1 &
SAGE_PID=$!
echo "   Sage Backend PID: $SAGE_PID"

# 等待 Sage 启动
sleep 8

# 3. 检查状态
echo ""
echo "✅ 服务状态:"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

# 检查 MCP Server
if lsof -i :8765 > /dev/null 2>&1; then
    echo "✓ Blog MCP Server: 运行中 (http://172.17.0.1:8765/sse)"
else
    echo "✗ Blog MCP Server: 启动失败"
fi

# 检查 Sage 后端
if curl -s http://127.0.0.1:8888/ > /dev/null 2>&1; then
    echo "✓ Sage Backend: 运行中 (http://0.0.0.0:8888)"
else
    echo "✗ Sage Backend: 启动失败"
fi

echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""
echo "🌐 访问地址: https://lizhiqi.site/sage/"
echo ""
echo "📝 日志文件:"
echo "   - Sage:  tail -f /tmp/sage.log"
echo "   - MCP:   tail -f /tmp/blog_mcp.log"
echo ""
echo "🛑 停止服务: pkill -f 'uvicorn.*8888'; pkill -f 'mcp_server.py'"
