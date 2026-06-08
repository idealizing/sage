/**
 * Sage - 统一工具入口
 * 管理 MCP、知识库、记忆 面板的显示/隐藏
 */

const SageTools = {
    currentTool: null,

    // 工具配置
    tools: {
        mcp: {
            icon: '🔧',
            title: '工具列表',
            render: async () => await SageMCP.renderPanel()
        },
        knowledge: {
            icon: '📚',
            title: '知识库',
            render: async () => await SageKnowledge.renderPanel()
        },
        memory: {
            icon: '🧠',
            title: '记忆',
            action: 'openMemoryPanel'  // 特殊处理：打开原有面板
        }
    },

    init() {
        // 绑定工具栏按钮点击事件
        document.querySelectorAll('.sage-toolbar-btn').forEach(btn => {
            btn.addEventListener('click', (e) => {
                const tool = btn.dataset.tool;
                if (tool) {
                    this.openTool(tool);
                }
            });
        });

        // 绑定面板关闭事件
        document.querySelector('.sage-tool-panel-close')?.addEventListener('click', () => {
            this.closeTool();
        });

        document.querySelector('.sage-tool-panel-overlay')?.addEventListener('click', () => {
            this.closeTool();
        });

        // 绑定关于弹窗事件
        this.initAboutModal();

        console.log('✅ SageTools 已初始化');
    },

    openTool(toolName) {
        const tool = this.tools[toolName];
        if (!tool) {
            console.error(`未知工具: ${toolName}`);
            return;
        }

        // 如果有特殊 action，执行它
        if (tool.action === 'openMemoryPanel') {
            this.openMemoryPanel();
            return;
        }

        this.currentTool = toolName;
        const panel = document.querySelector('.sage-tool-panel');
        const iconEl = panel.querySelector('.sage-tool-panel-icon');
        const titleEl = panel.querySelector('.sage-tool-panel-title');
        const bodyEl = panel.querySelector('.sage-tool-panel-body');

        // 设置标题
        iconEl.textContent = tool.icon;
        titleEl.textContent = tool.title;

        // 渲染内容
        bodyEl.innerHTML = '<div style="text-align: center; padding: 40px; color: var(--sage-text-tertiary);">加载中...</div>';

        // 调用渲染函数
        Promise.resolve(tool.render()).then(content => {
            bodyEl.innerHTML = content;
            this.initPanelContent(toolName);
        }).catch(e => {
            console.error('渲染面板失败:', e);
            bodyEl.innerHTML = `<div style="color: red; padding: 20px;">渲染失败: ${e.message}</div>`;
        });

        // 显示面板
        panel.style.display = 'flex';
    },

    // 打开原有的 Memory 面板
    openMemoryPanel() {
        const panel = document.querySelector('.sage-memory-panel');
        if (panel) {
            panel.style.display = 'flex';
            // 触发原来的初始化逻辑
            if (typeof SageUI !== 'undefined' && SageUI.MemoryViz && SageUI.MemoryViz.load) {
                SageUI.MemoryViz.load();
            }
        }
    },

    closeTool() {
        const panel = document.querySelector('.sage-tool-panel');
        panel.style.display = 'none';
        this.currentTool = null;
    },

    // 初始化面板内容（加载列表等）
    initPanelContent(toolName) {
        if (toolName === 'mcp') {
            // MCP 需要额外加载列表
            if (SageMCP.loadAndRenderList) {
                SageMCP.loadAndRenderList();
            }
        }
    },

    initAboutModal() {
        // 点击关于按钮显示弹窗
        document.getElementById('sage-about-trigger')?.addEventListener('click', (e) => {
            e.stopPropagation();
            this.showAbout();
        });

        // 点击遮罩关闭
        document.querySelector('.sage-about-modal-overlay')?.addEventListener('click', () => {
            this.hideAbout();
        });

        // 点击弹窗不关闭（阻止冒泡）
        document.querySelector('.sage-about-box')?.addEventListener('click', (e) => {
            e.stopPropagation();
        });
    },

    showAbout() {
        document.querySelector('.sage-about-modal').style.display = 'flex';
    },

    hideAbout() {
        document.querySelector('.sage-about-modal').style.display = 'none';
    }
};

// 页面加载完成后初始化
document.addEventListener('DOMContentLoaded', () => {
    SageTools.init();
});