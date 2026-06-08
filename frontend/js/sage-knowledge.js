/**
 * Sage - 知识库管理 UI（增强版）
 */

const SageKnowledge = {
    baseURL: '/sage/api/v1/rag',
    collections: [],
    selectedCollection: null,
    stats: null,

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

    // 获取统计信息
    async loadStats() {
        try {
            const res = await axios.get(`${this.baseURL}/collections/stats`);
            this.stats = res.data;
            return this.stats;
        } catch (e) {
            console.error('加载统计失败:', e);
            return null;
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
        await this.loadStats();

        return `
            <div class="knowledge-panel">
                ${this.stats ? this.renderStats() : ''}
                ${this.renderCreateForm()}
                ${this.renderCollectionsList()}
            </div>
            ${this.selectedCollection ? await this.renderDocumentSection() : ''}
        `;
    },

    // 渲染统计信息
    renderStats() {
        const s = this.stats;
        const fileTypes = Object.entries(s.file_type_distribution || {})
            .map(([type, count]) => `<span class="knowledge-stat-tag">${type}: ${count}</span>`)
            .join('');

        return `
            <div class="knowledge-stats">
                <div class="knowledge-stat-item">
                    <span class="knowledge-stat-value">${s.total_collections}</span>
                    <span class="knowledge-stat-label">知识库</span>
                </div>
                <div class="knowledge-stat-item">
                    <span class="knowledge-stat-value">${s.total_documents}</span>
                    <span class="knowledge-stat-label">文档</span>
                </div>
                <div class="knowledge-stat-item">
                    <span class="knowledge-stat-value">${s.total_chunks}</span>
                    <span class="knowledge-stat-label">片段</span>
                </div>
                <div class="knowledge-stat-item">
                    <span class="knowledge-stat-value">${s.storage_size_mb}</span>
                    <span class="knowledge-stat-label">MB</span>
                </div>
            </div>
            ${fileTypes ? `<div class="knowledge-stat-tags">${fileTypes}</div>` : ''}
        `;
    },

    // 渲染创建表单
    renderCreateForm() {
        return `
            <div class="knowledge-create-form">
                <input type="text" id="knowledge-name-input" placeholder="新知识库名称..." />
                <input type="text" id="knowledge-desc-input" placeholder="描述（可选）" />
                <button class="sage-btn sage-btn--primary sage-btn--sm" onclick="SageKnowledge.createNewCollection()">创建</button>
            </div>
        `;
    },

    // 渲染知识库列表
    renderCollectionsList() {
        if (this.collections.length === 0) {
            return `
                <div class="knowledge-empty">
                    <div class="knowledge-empty-icon">📚</div>
                    <div>暂无知识库</div>
                    <div class="knowledge-empty-hint">创建一个知识库并上传文档开始使用</div>
                </div>
            `;
        }

        return `
            <div class="knowledge-list">
                ${this.collections.map(col => this.renderCollectionItem(col)).join('')}
            </div>
        `;
    },

    // 渲染知识库项
    renderCollectionItem(col) {
        return `
            <div class="knowledge-item" onclick="SageKnowledge.selectCollection('${col.id}')">
                <div class="knowledge-item-info">
                    <div class="knowledge-item-name">${col.name}</div>
                    <div class="knowledge-item-meta">
                        ${col.description ? `<span class="knowledge-item-desc">${col.description}</span>` : ''}
                        <span>📄 ${col.document_count || 0}</span>
                        <span>📝 ${col.chunk_count || 0}</span>
                    </div>
                </div>
                <div class="knowledge-item-actions">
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
            <div class="knowledge-documents-section">
                <div class="knowledge-section-header">
                    <div>
                        <h3>${collection.name}</h3>
                        <div class="knowledge-section-meta">
                            📄 ${docs.length} 个文档 • 📝 ${collection.chunk_count || 0} 个片段
                        </div>
                    </div>
                    <button class="sage-btn sage-btn--ghost sage-btn--sm" onclick="SageKnowledge.selectedCollection = null; SageTools.openTool('knowledge')">← 返回</button>
                </div>

                <!-- 上传区域 -->
                <div class="knowledge-upload-zone" onclick="document.getElementById('knowledge-file-input').click()">
                    <div class="knowledge-upload-icon">📤</div>
                    <div class="knowledge-upload-text">点击或拖拽文件到此处上传</div>
                    <div class="knowledge-upload-hint">支持 PDF/Word/PPT/HTML/CSV/JSON/MD/TXT 等格式，单文件最大 50MB</div>
                    <input type="file" id="knowledge-file-input" style="display: none;" multiple onchange="SageKnowledge.handleUploadMulti(this)" />
                </div>

                <!-- 支持格式 -->
                <div class="knowledge-supported-types">
                    <span>支持格式：</span>
                    <span class="knowledge-type-tag">PDF</span>
                    <span class="knowledge-type-tag">Word</span>
                    <span class="knowledge-type-tag">PPT</span>
                    <span class="knowledge-type-tag">HTML</span>
                    <span class="knowledge-type-tag">CSV</span>
                    <span class="knowledge-type-tag">JSON</span>
                    <span class="knowledge-type-tag">Excel</span>
                    <span class="knowledge-type-tag">MD</span>
                    <span class="knowledge-type-tag">TXT</span>
                </div>

                <!-- 文档列表 -->
                ${docs.length > 0 ? `
                    <div class="knowledge-doc-list">
                        ${docs.map(doc => this.renderDocumentItem(doc)).join('')}
                    </div>
                ` : '<div class="knowledge-doc-empty">暂无文档，上传第一个文件开始</div>'}
            </div>
        `;
    },

    // 渲染文档项
    renderDocumentItem(doc) {
        const iconMap = {
            'pdf': '📕',
            'docx': '📘',
            'doc': '📘',
            'pptx': '📙',
            'ppt': '📙',
            'html': '🌐',
            'htm': '🌐',
            'csv': '📊',
            'json': '📋',
            'xlsx': '📗',
            'xls': '📗',
            'md': '📝',
            'txt': '📄'
        };
        const icon = iconMap[doc.file_type] || '📄';

        return `
            <div class="knowledge-doc-item">
                <div class="knowledge-doc-icon">${icon}</div>
                <div class="knowledge-doc-info">
                    <div class="knowledge-doc-name">${doc.filename}</div>
                    <div class="knowledge-doc-meta">${doc.chunk_count} 片段 • ${new Date(doc.created_at).toLocaleString()}</div>
                </div>
                <button class="sage-btn sage-btn--ghost sage-btn--sm" onclick="SageKnowledge.deleteDoc('${doc.id}', '${doc.filename}')"></button>
            </div>
        `;
    },

    // 创建新知识库
    async createNewCollection() {
        const nameInput = document.getElementById('knowledge-name-input');
        const descInput = document.getElementById('knowledge-desc-input');
        const name = nameInput?.value.trim();
        const description = descInput?.value.trim() || '';

        if (!name) {
            alert('请输入知识库名称');
            return;
        }

        try {
            await this.createCollection(name, description);
            nameInput.value = '';
            descInput.value = '';
            SageTools.openTool('knowledge');
        } catch (e) {
            alert('创建失败: ' + (e.response?.data?.detail || e.message));
        }
    },

    // 选择知识库
    selectCollection(id) {
        this.selectedCollection = id;
        SageTools.openTool('knowledge');
    },

    // 确认删除知识库
    confirmDelete(id, name) {
        if (confirm(`确定要删除知识库 "${name}" 吗？此操作不可恢复，包括所有文档和向量数据。`)) {
            this.deleteCollection(id).then(() => {
                SageTools.openTool('knowledge');
            }).catch(e => {
                alert('删除失败: ' + e.message);
            });
        }
    },

    // 处理多文件上传
    async handleUploadMulti(input) {
        const files = input.files;
        if (!files.length || !this.selectedCollection) return;

        // 检查文件大小
        for (const file of files) {
            if (file.size > 50 * 1024 * 1024) {
                alert(`文件 ${file.name} 超过 50MB 限制`);
                return;
            }
        }

        // 显示上传状态
        const uploadZone = input.closest('.knowledge-upload-zone');
        uploadZone.innerHTML = `<div class="knowledge-uploading">正在上传 ${files.length} 个文件...</div>`;

        let successCount = 0;
        let errorCount = 0;

        for (const file of files) {
            try {
                await this.uploadDocument(this.selectedCollection, file);
                successCount++;
            } catch (e) {
                console.error(`上传 ${file.name} 失败:`, e);
                errorCount++;
            }
        }

        // 刷新面板
        SageTools.openTool('knowledge');

        // 显示结果
        if (errorCount > 0) {
            alert(`上传完成：成功 ${successCount} 个，失败 ${errorCount} 个`);
        }
    },

    // 处理文件上传（保留单文件版本）
    async handleUpload(input) {
        const file = input.files[0];
        if (!file || !this.selectedCollection) return;

        if (file.size > 50 * 1024 * 1024) {
            alert('文件大小不能超过 50MB');
            return;
        }

        const uploadZone = input.closest('.knowledge-upload-zone');
        uploadZone.innerHTML = '<div class="knowledge-uploading">上传中...</div>';

        try {
            await this.uploadDocument(this.selectedCollection, file);
            SageTools.openTool('knowledge');
        } catch (e) {
            alert('上传失败: ' + e.message);
            SageTools.openTool('knowledge');
        }
    },

    // 删除文档
    async deleteDoc(id, filename) {
        if (!confirm(`确定要删除文档 "${filename}" 吗？`)) return;

        try {
            await this.deleteDocument(id);
            SageTools.openTool('knowledge');
        } catch (e) {
            alert('删除失败: ' + e.message);
        }
    }
};