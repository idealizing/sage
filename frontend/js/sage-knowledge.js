/**
 * Sage - 知识库管理 UI
 */

const SageKnowledge = {
    baseURL: '/sage/api/v1/rag',
    collections: [],
    selectedCollection: null,

    // 获取知识库列表
    async loadCollections() {
        try {
            const res = await axios.get(`${this.baseURL}/collections`);
            this.collections = res.data || [];
            return this.collections;
        } catch (e) {
            console.error('加载知识库失败:', e);
            return [];
        }
    },

    // 创建知识库
    async createCollection(name, description = '') {
        try {
            const res = await axios.post(`${this.baseURL}/collections`, { name, description });
            await this.loadCollections();
            return res.data;
        } catch (e) {
            console.error('创建知识库失败:', e);
            throw e;
        }
    },

    // 删除知识库
    async deleteCollection(id) {
        try {
            await axios.delete(`${this.baseURL}/collections/${id}`);
            await this.loadCollections();
            if (this.selectedCollection === id) {
                this.selectedCollection = null;
            }
        } catch (e) {
            console.error('删除知识库失败:', e);
            throw e;
        }
    },

    // 获取知识库中的文档
    async loadDocuments(collectionId) {
        try {
            const res = await axios.get(`${this.baseURL}/collections/${collectionId}/documents`);
            return res.data || [];
        } catch (e) {
            console.error('加载文档失败:', e);
            return [];
        }
    },

    // 上传文档
    async uploadDocument(collectionId, file) {
        const formData = new FormData();
        formData.append('file', file);
        try {
            const res = await axios.post(`${this.baseURL}/collections/${collectionId}/documents`, formData, {
                headers: { 'Content-Type': 'multipart/form-data' }
            });
            return res.data;
        } catch (e) {
            console.error('上传文档失败:', e);
            throw e;
        }
    },

    // 删除文档
    async deleteDocument(id) {
        try {
            await axios.delete(`${this.baseURL}/documents/${id}`);
        } catch (e) {
            console.error('删除文档失败:', e);
            throw e;
        }
    },

    // 渲染面板
    async renderPanel() {
        await this.loadCollections();

        return `
            <div class="sage-knowledge-section">
                <div class="sage-knowledge-create-form">
                    <input type="text" id="knowledge-name-input" placeholder="新知识库名称..." />
                    <button class="sage-btn sage-btn--primary sage-btn--sm" onclick="SageKnowledge.createNewCollection()">创建</button>
                </div>
                <div class="sage-knowledge-list" id="knowledge-list">
                    ${this.collections.map(col => this.renderCollectionItem(col)).join('')}
                </div>
            </div>
            ${this.selectedCollection ? await this.renderDocumentSection() : ''}
        `;
    },

    // 渲染知识库项
    renderCollectionItem(col) {
        return `
            <div class="sage-knowledge-item" onclick="SageKnowledge.selectCollection('${col.id}')">
                <div class="sage-knowledge-item-info">
                    <div class="sage-knowledge-item-name">${col.name}</div>
                    <div class="sage-knowledge-item-meta">${col.document_count || 0} 个文档 • ${col.chunk_count || 0} 个片段</div>
                </div>
                <div class="sage-knowledge-item-actions">
                    <button class="sage-btn sage-btn--ghost sage-btn--sm" onclick="event.stopPropagation(); SageKnowledge.confirmDelete('${col.id}', '${col.name}')"></button>
                </div>
            </div>
        `;
    },

    // 渲染文档区域
    async renderDocumentSection() {
        const collection = this.collections.find(c => c.id === this.selectedCollection);
        if (!collection) return '';

        const docs = await this.loadDocuments(this.selectedCollection);

        return `
            <div class="sage-knowledge-section">
                <div class="sage-knowledge-section-title">
                    ${collection.name} - 文档管理
                    <button class="sage-btn sage-btn--ghost sage-btn--sm" style="float: right;" onclick="SageKnowledge.selectedCollection = null; SageTools.openTool('knowledge')">← 返回</button>
                </div>

                <!-- 上传区域 -->
                <div class="sage-knowledge-upload" onclick="document.getElementById('knowledge-file-input').click()">
                    <div class="sage-knowledge-upload-icon"></div>
                    <div class="sage-knowledge-upload-text">点击上传文档 (PDF/Word/PPT/MD/TXT)</div>
                    <input type="file" id="knowledge-file-input" style="display: none;" accept=".pdf,.docx,.pptx,.md,.txt" onchange="SageKnowledge.handleUpload(this)" />
                </div>

                <!-- 文档列表 -->
                ${docs.length > 0 ? `
                    <div class="sage-document-list">
                        ${docs.map(doc => this.renderDocumentItem(doc)).join('')}
                    </div>
                ` : '<div style="text-align: center; color: var(--sage-text-tertiary); padding: 20px;">暂无文档</div>'}
            </div>
        `;
    },

    // 渲染文档项
    renderDocumentItem(doc) {
        const iconMap = {
            'pdf': '',
            'docx': '',
            'pptx': '',
            'md': '',
            'txt': ''
        };
        const icon = iconMap[doc.file_type] || '';

        return `
            <div class="sage-document-item">
                <div class="sage-document-item-info">
                    <span class="sage-document-icon">${icon}</span>
                    <span>${doc.filename}</span>
                    <span style="color: var(--sage-text-tertiary); font-size: 12px;">(${doc.chunk_count} 片段)</span>
                </div>
                <button class="sage-btn sage-btn--ghost sage-btn--sm" onclick="SageKnowledge.deleteDoc('${doc.id}')"></button>
            </div>
        `;
    },

    // 创建新知识库
    async createNewCollection() {
        const input = document.getElementById('knowledge-name-input');
        const name = input.value.trim();
        if (!name) return;

        try {
            await this.createCollection(name);
            input.value = '';
            // 刷新面板
            SageTools.openTool('knowledge');
        } catch (e) {
            alert('创建失败: ' + e.message);
        }
    },

    // 选择知识库
    selectCollection(id) {
        this.selectedCollection = id;
        SageTools.openTool('knowledge');
    },

    // 确认删除知识库
    confirmDelete(id, name) {
        if (confirm(`确定要删除知识库 "${name}" 吗？此操作不可恢复。`)) {
            this.deleteCollection(id).then(() => {
                SageTools.openTool('knowledge');
            });
        }
    },

    // 处理文件上传
    async handleUpload(input) {
        const file = input.files[0];
        if (!file || !this.selectedCollection) return;

        // 检查文件大小 (50MB)
        if (file.size > 50 * 1024 * 1024) {
            alert('文件大小不能超过 50MB');
            return;
        }

        try {
            // 显示加载状态
            const uploadDiv = input.closest('.sage-knowledge-upload');
            uploadDiv.innerHTML = '<div style="padding: 20px;">上传中...</div>';

            await this.uploadDocument(this.selectedCollection, file);

            // 刷新面板
            SageTools.openTool('knowledge');
        } catch (e) {
            alert('上传失败: ' + e.message);
        }
    },

    // 删除文档
    async deleteDoc(id) {
        if (!confirm('确定要删除这个文档吗？')) return;

        try {
            await this.deleteDocument(id);
            // 刷新面板
            SageTools.openTool('knowledge');
        } catch (e) {
            alert('删除失败: ' + e.message);
        }
    }
};