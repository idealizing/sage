/**
 * Sage - 记忆管理 UI
 */

const SageMemory = {
    baseURL: '/sage/api/v1',
    memories: [],

    // 获取记忆列表
    async loadMemories() {
        try {
            const res = await axios.get(`${this.baseURL}/memory/list`);
            this.memories = res.data || [];
            return this.memories;
        } catch (e) {
            console.error('加载记忆失败:', e);
            return [];
        }
    },

    // 删除记忆
    async deleteMemory(key) {
        try {
            await axios.delete(`${this.baseURL}/memory/${key}`);
            await this.loadMemories();
        } catch (e) {
            console.error('删除记忆失败:', e);
            throw e;
        }
    },

    // 渲染面板
    async renderPanel() {
        await this.loadMemories();

        // 统计信息
        const typeStats = {};
        this.memories.forEach(m => {
            const type = m.type || 'unknown';
            typeStats[type] = (typeStats[type] || 0) + 1;
        });

        return `
            <div class="sage-knowledge-section">
                <!-- 统计 -->
                <div style="display: flex; gap: 8px; margin-bottom: 16px; flex-wrap: wrap;">
                    ${Object.entries(typeStats).map(([type, count]) => `
                        <span style="padding: 4px 10px; background: var(--sage-hover); border-radius: 12px; font-size: 12px;">
                            ${type}: ${count}
                        </span>
                    `).join('')}
                </div>

                <!-- 记忆列表 -->
                <div class="sage-knowledge-list" id="memory-list">
                    ${this.memories.length === 0 ? `
                        <div style="text-align: center; color: var(--sage-text-tertiary); padding: 40px;">
                            暂无记忆<br/>
                            <span style="font-size: 12px;">与 Agent 对话时保存的重要信息会显示在这里</span>
                        </div>
                    ` : this.memories.map(m => this.renderMemoryItem(m)).join('')}
                </div>
            </div>
        `;
    },

    // 渲染记忆项
    renderMemoryItem(memory) {
        const typeIcon = {
            'entity': '',
            'preference': '',
            'fact': '',
            'event': ''
        }[memory.type] || '';

        const createdAt = memory.created_at ? new Date(memory.created_at).toLocaleDateString() : '';

        return `
            <div class="sage-knowledge-item" style="flex-direction: column; align-items: flex-start; gap: 8px;">
                <div style="display: flex; align-items: center; justify-content: space-width: 100%; width: 100%;">
                    <div class="sage-knowledge-item-info" style="flex: 1;">
                        <div style="display: flex; align-items: center; gap: 8px;">
                            <span>${typeIcon}</span>
                            <span class="sage-knowledge-item-name">${memory.content?.substring(0, 50) || '(空)'}...</span>
                        </div>
                        <div class="sage-knowledge-item-meta">${memory.type} • ${createdAt}</div>
                    </div>
                    <div class="sage-knowledge-item-actions">
                        <button class="sage-btn sage-btn--ghost sage-btn--sm" onclick="SageMemory.confirmDelete('${memory.key}')"></button>
                    </div>
                </div>
                ${memory.keyword ? `<span style="font-size: 11px; padding: 2px 8px; background: var(--sage-primary); color: white; border-radius: 4px;">${memory.keyword}</span>` : ''}
            </div>
        `;
    },

    // 确认删除记忆
    confirmDelete(key) {
        if (confirm('确定要删除这条记忆吗？')) {
            this.deleteMemory(key).then(() => {
                SageTools.openTool('memory');
            }).catch(e => {
                alert('删除失败: ' + e.message);
            });
        }
    }
};