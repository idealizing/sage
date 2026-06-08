/**
 * Sage - MCP 工具管理 UI
 * 更完整的 MCP 服务管理界面
 */

const SageMCP = {
    baseURL: '/sage/api/v1',
    adminPassword: '',
    expandedId: null,  // 当前展开的 MCP ID

    setPassword(pwd) {
        this.adminPassword = pwd;
        SageCore.Storage.set('sage_mcp_pwd', pwd);
    },

    clearPassword() {
        this.adminPassword = '';
        SageCore.Storage.remove('sage_mcp_pwd');
    },

    authHeaders() {
        return {
            'Content-Type': 'application/json',
            'X-Admin-Password': this.adminPassword
        };
    },

    baseHeaders() {
        return { 'Content-Type': 'application/json' };
    },

    async create(config) {
        return axios.post(`${this.baseURL}/admin/mcp-servers`, config, {
            headers: this.authHeaders()
        });
    },

    async list() {
        return axios.get(`${this.baseURL}/admin/mcp-servers`, {
            headers: this.baseHeaders()
        });
    },

    async delete(id) {
        return axios.delete(`${this.baseURL}/admin/mcp-servers/${id}`, {
            headers: this.authHeaders()
        });
    },

    async start(id) {
        return axios.post(`${this.baseURL}/admin/mcp-servers/${id}/start`, {}, {
            headers: this.baseHeaders()
        });
    },

    async stop(id) {
        return axios.post(`${this.baseURL}/admin/mcp-servers/${id}/stop`, {}, {
            headers: this.baseHeaders()
        });
    },

    async restart(id) {
        return axios.post(`${this.baseURL}/admin/mcp-servers/${id}/restart`, {}, {
            headers: this.baseHeaders()
        });
    },

    async getDetail(id) {
        return axios.get(`${this.baseURL}/admin/mcp-servers/${id}`, {
            headers: this.baseHeaders()
        });
    },

    async getLogs(id) {
        return axios.get(`${this.baseURL}/admin/mcp-servers/${id}/logs`, {
            headers: this.baseHeaders()
        });
    },

    async testConnection(id) {
        return axios.post(`${this.baseURL}/admin/mcp-servers/${id}/test`, {}, {
            headers: this.baseHeaders()
        });
    },

    // 渲染主面板
    async renderPanel() {
        if (!this.adminPassword) {
            const saved = SageCore.Storage.get('sage_mcp_pwd');
            if (saved) this.adminPassword = saved;
        }

        const needsPassword = !this.adminPassword;

        return `
            <div class="mcp-panel">
                ${needsPassword ? this.renderPasswordPrompt() : this.renderMainContent()}
            </div>
            ${needsPassword ? '' : '<div id="mcp-add-dialog" style="display: none;"></div>'}
            ${needsPassword ? '' : '<div id="mcp-detail-dialog" style="display: none;"></div>'}
        `;
    },

    renderPasswordPrompt() {
        return `
            <div class="mcp-password-section">
                <div class="mcp-lock-icon">🔐</div>
                <div class="mcp-password-title">MCP 管理</div>
                <div class="mcp-password-desc">请输入管理密码以管理 MCP 服务</div>
                <div class="mcp-password-form">
                    <input type="password" id="mcp-password-input" placeholder="管理密码" />
                    <button class="sage-btn sage-btn--primary" onclick="SageMCP.verifyPassword()">验证</button>
                </div>
            </div>
        `;
    },

    renderMainContent() {
        return `
            <div class="mcp-header">
                <div class="mcp-header-info">
                    <span class="mcp-verified-icon">✓</span>
                    <span>已验证</span>
                </div>
                <button class="sage-btn sage-btn--ghost sage-btn--sm" onclick="SageMCP.clearPassword(); SageTools.openTool('mcp');">退出</button>
            </div>
            <div class="mcp-actions">
                <button class="sage-btn sage-btn--primary sage-btn--sm" onclick="SageMCP.showAddDialog()">+ 添加服务</button>
            </div>
            <div class="mcp-list" id="mcp-list">
                <div class="mcp-loading">加载中...</div>
            </div>
        `;
    },

    verifyPassword() {
        const input = document.getElementById('mcp-password-input');
        const pwd = input?.value;
        if (!pwd) return;

        this.setPassword(pwd);
        this.list().then(() => {
            SageTools.openTool('mcp');
        }).catch(e => {
            alert('密码错误');
            this.clearPassword();
            SageTools.openTool('mcp');
        });
    },

    // 加载并��染 MCP 列表
    loadAndRenderList() {
        const listEl = document.getElementById('mcp-list');
        if (!listEl) return;

        this.list().then(res => {
            const servers = res.data || [];
            if (servers.length === 0) {
                listEl.innerHTML = this.renderEmptyState();
                return;
            }
            listEl.innerHTML = servers.map(s => this.renderMCPCard(s)).join('');
        }).catch(e => {
            listEl.innerHTML = `<div class="mcp-error">加载失败: ${e.message}</div>`;
        });
    },

    renderEmptyState() {
        return `
            <div class="mcp-empty">
                <div class="mcp-empty-icon">🔌</div>
                <div class="mcp-empty-title">暂无 MCP 服务</div>
                <div class="mcp-empty-desc">点击"添加服务"来配置第一个 MCP 服务</div>
            </div>
        `;
    },

    renderMCPCard(server) {
        const statusClass = {
            'running': 'mcp-status-active',
            'active': 'mcp-status-active',
            'inactive': 'mcp-status-inactive',
            'error': 'mcp-status-error',
            'connecting': 'mcp-status-connecting',
            'not_found': 'mcp-status-inactive'
        }[server.status] || 'mcp-status-inactive';

        const statusText = {
            'running': '运行中',
            'active': '运行中',
            'inactive': '已停止',
            'error': '错误',
            'connecting': '连接中',
            'not_found': '未知'
        }[server.status] || '未知';

        const isExpanded = this.expandedId === server.id;

        return `
            <div class="mcp-card ${isExpanded ? 'mcp-card-expanded' : ''}">
                <div class="mcp-card-header" onclick="SageMCP.toggleExpand('${server.id}')">
                    <div class="mcp-card-info">
                        <div class="mcp-card-name">${server.name}</div>
                        <div class="mcp-card-meta">
                            <span class="mcp-status-dot ${statusClass}"></span>
                            <span>${statusText}</span>
                            <span class="mcp-divider">•</span>
                            <span>${server.tools_count || 0} 个工具</span>
                        </div>
                    </div>
                    <div class="mcp-card-actions">
                        <!-- 滑块开关 -->
                        <label class="mcp-switch" onclick="event.stopPropagation();">
                            <input type="checkbox" ${server.status === 'running' ? 'checked' : ''} onchange="SageMCP.toggleStatus('${server.id}', this.checked)">
                            <span class="mcp-switch-slider"></span>
                        </label>
                        <button class="mcp-action-btn" onclick="event.stopPropagation(); SageMCP.restart('${server.id}')" title="重启">↻</button>
                        <button class="mcp-action-btn mcp-action-btn--danger" onclick="event.stopPropagation(); SageMCP.confirmDelete('${server.id}', '${server.name}')" title="删除">✕</button>
                    </div>
                </div>
                ${isExpanded ? this.renderExpandedSection(server) : ''}
            </div>
        `;
    },

    renderExpandedSection(server) {
        const tools = server.tools || [];
        const toolList = tools.length > 0
            ? tools.map(t => `<span class="mcp-tool-tag">${t}</span>`).join('')
            : '<span class="mcp-no-tools">暂无工具</span>';

        return `
            <div class="mcp-card-body">
                <div class="mcp-section">
                    <div class="mcp-section-title">配置信息</div>
                    <div class="mcp-config-grid">
                        <div class="mcp-config-item">
                            <span class="mcp-config-label">传输类型</span>
                            <span class="mcp-config-value">${server.transport_type || '-'}</span>
                        </div>
                        <div class="mcp-config-item">
                            <span class="mcp-config-label">命令/URL</span>
                            <span class="mcp-config-value mcp-config-value--mono">${server.command || server.url || '-'}</span>
                        </div>
                        ${server.args ? `
                            <div class="mcp-config-item">
                                <span class="mcp-config-label">参数</span>
                                <span class="mcp-config-value mcp-config-value--mono">${server.args.join(' ')}</span>
                            </div>
                        ` : ''}
                    </div>
                </div>
                <div class="mcp-section">
                    <div class="mcp-section-title">可用工具 (${tools.length})</div>
                    <div class="mcp-tools-list">
                        ${toolList}
                    </div>
                </div>
                <div class="mcp-section">
                    <div class="mcp-section-title">操作</div>
                    <div class="mcp-operation-btns">
                        <button class="sage-btn sage-btn--sm sage-btn--ghost" onclick="SageMCP.testConnection('${server.id}')">测试连接</button>
                        <button class="sage-btn sage-btn--sm sage-btn--ghost" onclick="SageMCP.showDetail('${server.id}')">查看详情</button>
                    </div>
                </div>
            </div>
        `;
    },

    toggleExpand(id) {
        if (this.expandedId === id) {
            this.expandedId = null;
        } else {
            this.expandedId = id;
        }
        // 刷新列表
        this.loadAndRenderList();
    },

    showAddDialog() {
        const dialog = document.getElementById('mcp-add-dialog');
        if (!dialog) return;

        dialog.style.display = 'block';
        dialog.innerHTML = `
            <div class="mcp-add-overlay" onclick="SageMCP.hideAddDialog()"></div>
            <div class="mcp-add-box">
                <div class="mcp-add-header">
                    <h3>添加 MCP 服务</h3>
                    <button class="mcp-add-close" onclick="SageMCP.hideAddDialog()">✕</button>
                </div>
                <div class="mcp-add-form">
                    <div class="mcp-form-group">
                        <label>服务名称 *</label>
                        <input type="text" id="mcp-name" placeholder="例如: filesystem, github" />
                    </div>
                    <div class="mcp-form-group">
                        <label>传输类型 *</label>
                        <select id="mcp-transport">
                            <option value="stdio">stdio (本地命令)</option>
                            <option value="sse">SSE</option>
                            <option value="streamable-http">Streamable HTTP</option>
                        </select>
                    </div>
                    <div class="mcp-form-group" id="mcp-command-group">
                        <label>命令 *</label>
                        <input type="text" id="mcp-command" placeholder="npx -y @modelcontextprotocol/server-filesystem ./data" />
                        <span class="mcp-form-hint">对于 stdio 类型，输入完整的命令</span>
                    </div>
                    <div class="mcp-form-group" id="mcp-url-group" style="display: none;">
                        <label>URL *</label>
                        <input type="text" id="mcp-url" placeholder="https://mcp-server.example.com" />
                    </div>
                    <div class="mcp-form-group">
                        <label>环境变量 (JSON 格式，可选)</label>
                        <textarea id="mcp-env" placeholder='{"KEY": "value"}'></textarea>
                    </div>
                    <div class="mcp-form-group">
                        <label>
                            <input type="checkbox" id="mcp-auto-start" checked />
                            自动启动
                        </label>
                    </div>
                </div>
                <div class="mcp-add-footer">
                    <button class="sage-btn sage-btn--ghost" onclick="SageMCP.hideAddDialog()">取消</button>
                    <button class="sage-btn sage-btn--primary" onclick="SageMCP.createNew()">创建</button>
                </div>
            </div>
        `;

        // 监听传输类型变化
        document.getElementById('mcp-transport').addEventListener('change', function() {
            const isStdio = this.value === 'stdio';
            document.getElementById('mcp-command-group').style.display = isStdio ? 'block' : 'none';
            document.getElementById('mcp-url-group').style.display = isStdio ? 'none' : 'block';
        });
    },

    hideAddDialog() {
        const dialog = document.getElementById('mcp-add-dialog');
        if (dialog) dialog.style.display = 'none';
    },

    createNew() {
        const name = document.getElementById('mcp-name')?.value;
        const transport = document.getElementById('mcp-transport')?.value;
        const command = document.getElementById('mcp-command')?.value;
        const url = document.getElementById('mcp-url')?.value;
        const envStr = document.getElementById('mcp-env')?.value;
        const autoStart = document.getElementById('mcp-auto-start')?.checked;

        if (!name) {
            alert('请输入服务名称');
            return;
        }

        if (transport === 'stdio' && !command) {
            alert('请输入命令');
            return;
        }

        if (transport !== 'stdio' && !url) {
            alert('请输入 URL');
            return;
        }

        let env = {};
        if (envStr) {
            try {
                env = JSON.parse(envStr);
            } catch(e) {
                alert('环境变量 JSON 格式错误');
                return;
            }
        }

        const config = {
            name,
            transport_type: transport,
            auto_start: autoStart,
            env
        };

        if (transport === 'stdio') {
            config.command = command;
            config.args = [];
        } else {
            config.url = url;
        }

        this.create(config).then(() => {
            this.hideAddDialog();
            this.loadAndRenderList();
        }).catch(e => {
            alert('创建失败: ' + (e.response?.data?.detail || e.message));
        });
    },

    showDetail(id) {
        this.getDetail(id).then(res => {
            const server = res.data;
            alert(`MCP 服务详情:\n\n名称: ${server.name}\n状态: ${server.status}\n工具数: ${server.tools_count}\n传输: ${server.transport_type}\n命令/URL: ${server.command || server.url}`);
        }).catch(e => {
            alert('获取详情失败: ' + e.message);
        });
    },

    testConnection(id) {
        const btn = event.target;
        btn.textContent = '测试中...';
        btn.disabled = true;

        this.testConnection(id).then(res => {
            btn.textContent = '���试连接';
            btn.disabled = false;
            if (res.data.success) {
                alert('连接成功!');
            } else {
                alert('连接失败: ' + res.data.error);
            }
        }).catch(e => {
            btn.textContent = '测试连接';
            btn.disabled = false;
            alert('测试失败: ' + e.message);
        });
    },

    confirmDelete(id, name) {
        if (confirm(`确定要删除 MCP "${name}" 吗？此操作不可恢复。`)) {
            this.delete(id).then(() => {
                this.loadAndRenderList();
            }).catch(e => {
                alert('删除失败: ' + e.message);
            });
        }
    },

    // 切换 MCP 状态（滑块开关）
    toggleStatus(id, checked) {
        if (checked) {
            this.start(id).then(() => {
                this.loadAndRenderList();
            }).catch(e => {
                alert('启动失败: ' + e.message);
                this.loadAndRenderList();
            });
        } else {
            this.stop(id).then(() => {
                this.loadAndRenderList();
            }).catch(e => {
                alert('停止失败: ' + e.message);
                this.loadAndRenderList();
            });
        }
    }
};

window.SageMCP = SageMCP;