#!/bin/bash
# Sage 停止脚本

echo "🛑 停止 Sage 服务..."

# 停止 Sage 后端
pkill -f "uvicorn main:app --host 0.0.0.0 --port 8888" 2>/dev/null || true
echo "   ✓ Sage Backend 已停止"

# 停止 MCP Server
pkill -f "mcp_server.py --mode sse" 2>/dev/null || true
echo "   ✓ Blog MCP Server 已停止"

# 确认端口已释放
sleep 2
if lsof -i :8888 > /dev/null 2>&1; then
    echo "   ⚠ 端口 8888 仍被占用"
fi
if lsof -i :8765 > /dev/null 2>&1; then
    echo "   ⚠ 端口 8765 仍被占用"
fi

echo "✅ 所有服务已停止"