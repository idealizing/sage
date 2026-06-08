/**
 * Sage - UI Module
 * UI components, rendering, and interactions
 */

const { State, Utils, API, SessionManager } = SageCore;

// ===== Theme Manager =====
const Theme = {
  init() {
    const saved = localStorage.getItem('sage_theme') || 'light';
    this.set(saved);
  },

  toggle() {
    const current = localStorage.getItem('sage_theme') || 'light';
    const next = current === 'dark' ? 'light' : 'dark';
    this.set(next);
  },

  set(theme) {
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem('sage_theme', theme);

    // 更新按钮图标
    const btn = document.querySelector('.sage-theme-btn');
    if (btn) {
      btn.textContent = theme === 'dark' ? '🌙' : '☀️';
      btn.title = theme === 'dark' ? '切换到亮色模式' : '切换到深色模式';
    }

    // 更新代码高亮主题
    const hljsTheme = document.getElementById('hljs-theme');
    if (hljsTheme) {
      hljsTheme.href = theme === 'dark'
        ? 'https://cdn.jsdelivr.net/npm/highlight.js@11.9.0/styles/tokyo-night-dark.min.css'
        : 'https://cdn.jsdelivr.net/npm/highlight.js@11.9.0/styles/github.min.css';
    }
  }
};

// ===== Toast System =====
const Toast = {
  container: null,
  id: 0,

  init() {
    this.container = document.createElement('div');
    this.container.className = 'sage-toast-container';
    document.body.appendChild(this.container);
  },

  show(message, type = 'info') {
    if (!this.container) this.init();

    const id = ++this.id;
    const toast = document.createElement('div');
    toast.className = `sage-toast sage-toast--${type}`;
    toast.textContent = message;

    this.container.appendChild(toast);

    setTimeout(() => {
      toast.style.opacity = '0';
      toast.style.transform = 'translateY(-10px)';
      setTimeout(() => toast.remove(), 200);
    }, 3000);
  },

  success(msg) { this.show(msg, 'success'); },
  error(msg) { this.show(msg, 'error'); },
  warning(msg) { this.show(msg, 'warning'); },
  info(msg) { this.show(msg, 'info'); }
};

// ===== Modal System =====
const Modal = {
  confirm(message, title = '确认') {
    return new Promise((resolve) => {
      const overlay = document.createElement('div');
      overlay.className = 'sage-modal-overlay';
      overlay.innerHTML = `
        <div class="sage-modal">
          <div class="sage-modal-title">${title}</div>
          <div class="sage-modal-body">${message}</div>
          <div class="sage-modal-actions">
            <button class="sage-btn sage-btn--secondary" data-action="cancel">取消</button>
            <button class="sage-btn sage-btn--danger" data-action="confirm">确定</button>
          </div>
        </div>
      `;

      document.body.appendChild(overlay);

      const cleanup = (result) => {
        overlay.style.opacity = '0';
        setTimeout(() => overlay.remove(), 200);
        resolve(result);
      };

      overlay.addEventListener('click', (e) => {
        if (e.target === overlay) cleanup(false);
      });

      overlay.querySelector('[data-action="cancel"]').addEventListener('click', () => cleanup(false));
      overlay.querySelector('[data-action="confirm"]').addEventListener('click', () => cleanup(true));
    });
  },

  prompt(message, title = '输入') {
    return new Promise((resolve) => {
      const overlay = document.createElement('div');
      overlay.className = 'sage-modal-overlay';
      overlay.innerHTML = `
        <div class="sage-modal">
          <div class="sage-modal-title">${title}</div>
          <div class="sage-modal-body">
            <p>${message}</p>
            <input type="text" class="sage-form-input" style="margin-top: 12px;" autofocus>
          </div>
          <div class="sage-modal-actions">
            <button class="sage-btn sage-btn--secondary" data-action="cancel">取消</button>
            <button class="sage-btn sage-btn--primary" data-action="confirm">确定</button>
          </div>
        </div>
      `;

      document.body.appendChild(overlay);
      const input = overlay.querySelector('input');
      input.focus();

      const cleanup = (result) => {
        overlay.style.opacity = '0';
        setTimeout(() => overlay.remove(), 200);
        resolve(result);
      };

      input.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') cleanup(input.value);
        if (e.key === 'Escape') cleanup(null);
      });

      overlay.querySelector('[data-action="cancel"]').addEventListener('click', () => cleanup(null));
      overlay.querySelector('[data-action="confirm"]').addEventListener('click', () => cleanup(input.value));
    });
  },

  form(config) {
    return new Promise((resolve) => {
      const { title = '表单', fields = [], submitText = '提交' } = config;

      const overlay = document.createElement('div');
      overlay.className = 'sage-modal-overlay';

      const fieldsHtml = fields.map(field => {
        const { name, label, type = 'text', placeholder = '', required = false, options = [] } = field;
        let inputHtml = '';

        if (type === 'select') {
          inputHtml = `<select class="sage-form-input" name="${name}" ${required ? 'required' : ''}>
            ${options.map(opt => `<option value="${opt.value}">${opt.label}</option>`).join('')}
          </select>`;
        } else if (type === 'textarea') {
          inputHtml = `<textarea class="sage-form-input" name="${name}" placeholder="${placeholder}" rows="3" ${required ? 'required' : ''}></textarea>`;
        } else {
          inputHtml = `<input type="${type}" class="sage-form-input" name="${name}" placeholder="${placeholder}" ${required ? 'required' : ''}>`;
        }

        return `
          <div class="sage-form-field">
            <label class="sage-form-label">${label}${required ? ' *' : ''}</label>
            ${inputHtml}
          </div>
        `;
      }).join('');

      overlay.innerHTML = `
        <div class="sage-modal sage-modal--form">
          <div class="sage-modal-title">${title}</div>
          <div class="sage-modal-body">
            <form class="sage-form">${fieldsHtml}</form>
          </div>
          <div class="sage-modal-actions">
            <button class="sage-btn sage-btn--secondary" data-action="cancel">取消</button>
            <button class="sage-btn sage-btn--primary" data-action="submit">${submitText}</button>
          </div>
        </div>
      `;

      document.body.appendChild(overlay);
      overlay.querySelector('input, select, textarea')?.focus();

      const cleanup = (result) => {
        overlay.style.opacity = '0';
        setTimeout(() => overlay.remove(), 200);
        resolve(result);
      };

      const getFormData = () => {
        const form = overlay.querySelector('form');
        const formData = new FormData(form);
        const data = {};
        formData.forEach((value, key) => {
          data[key] = value;
        });
        return data;
      };

      overlay.addEventListener('click', (e) => {
        if (e.target === overlay) cleanup(null);
      });

      overlay.querySelector('[data-action="cancel"]').addEventListener('click', () => cleanup(null));
      overlay.querySelector('[data-action="submit"]').addEventListener('click', (e) => {
        e.preventDefault();
        cleanup(getFormData());
      });

      overlay.querySelector('form').addEventListener('keydown', (e) => {
        if (e.key === 'Enter' && e.target.tagName !== 'TEXTAREA') {
          e.preventDefault();
          cleanup(getFormData());
        }
        if (e.key === 'Escape') cleanup(null);
      });
    });
  }
};

// ===== Lightbox =====
const Lightbox = {
  show(url) {
    const overlay = document.createElement('div');
    overlay.className = 'sage-lightbox';
    overlay.innerHTML = `
      <button class="sage-lightbox-close">×</button>
      <img src="${url}" alt="Preview">
    `;

    document.body.appendChild(overlay);

    const close = () => {
      overlay.style.opacity = '0';
      setTimeout(() => overlay.remove(), 200);
    };

    overlay.addEventListener('click', (e) => {
      if (e.target === overlay) close();
    });

    overlay.querySelector('.sage-lightbox-close').addEventListener('click', close);

    const onKeydown = (e) => {
      if (e.key === 'Escape') {
        close();
        document.removeEventListener('keydown', onKeydown);
      }
    };
    document.addEventListener('keydown', onKeydown);
  }
};

// ===== Markdown Renderer =====
const Markdown = {
  init() {
    if (typeof marked === 'undefined') return;

    marked.setOptions({
      breaks: true,
      gfm: true,
      headerIds: false,
      mangle: false,
      highlight: (code, lang) => {
        if (lang && hljs.getLanguage(lang)) {
          try {
            return hljs.highlight(code, { language: lang }).value;
          } catch (e) {}
        }
        return hljs.highlightAuto(code).value;
      }
    });
  },

  render(content) {
    if (!content) return '';
    if (typeof marked === 'undefined') return content;

    const html = marked.parse(content);

    if (typeof DOMPurify !== 'undefined') {
      return DOMPurify.sanitize(html, {
        ALLOWED_TAGS: [
          'p', 'br', 'strong', 'em', 'u', 'code', 'pre', 'a', 'img',
          'ul', 'ol', 'li', 'blockquote', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
          'table', 'thead', 'tbody', 'tr', 'th', 'td', 'hr', 'div', 'span'
        ],
        ALLOWED_ATTR: ['href', 'src', 'alt', 'title', 'class', 'target']
      });
    }

    return html;
  },

  addCopyButtons(container) {
    if (!container) return;

    container.querySelectorAll('pre').forEach(pre => {
      if (pre.querySelector('.sage-copy-btn')) return;

      const btn = document.createElement('button');
      btn.className = 'sage-copy-btn';
      btn.textContent = '复制';

      btn.addEventListener('click', async () => {
        const code = pre.querySelector('code')?.textContent || pre.textContent;
        try {
          await navigator.clipboard.writeText(code);
          btn.textContent = '已复制!';
          btn.classList.add('sage-copy-btn--copied');
          setTimeout(() => {
            btn.textContent = '复制';
            btn.classList.remove('sage-copy-btn--copied');
          }, 2000);
        } catch {
          btn.textContent = '失败';
          setTimeout(() => btn.textContent = '复制', 2000);
        }
      });

      pre.appendChild(btn);
    });
  }
};

// ===== Sidebar Component =====
const Sidebar = {
  element: null,
  listElement: null,

  init() {
    this.element = document.querySelector('.sage-sidebar');
    this.listElement = document.querySelector('.sage-session-list');
    this.overlay = document.querySelector('.sage-sidebar-overlay');

    // Subscribe to state changes
    State.subscribe('sessions', () => this.render());
    State.subscribe('currentSessionId', () => this.render());
    State.subscribe('sidebarOpen', (open) => {
      this.element.classList.toggle('sage-sidebar--open', open);
      this.overlay?.classList.toggle('sage-sidebar-overlay--visible', open);
      // 禁止/允许背景滚动
      document.body.style.overflow = open ? 'hidden' : '';
    });

    this.bindEvents();
    this.render();
  },

  bindEvents() {
    // Close sidebar when clicking overlay
    this.overlay?.addEventListener('click', () => {
      State.set('sidebarOpen', false);
    });

    // Menu button behavior: desktop shows dropdown, mobile toggles sidebar
    const menuBtn = document.querySelector('.sage-menu-btn');
    const dropdown = document.querySelector('.sage-dropdown');

    menuBtn?.addEventListener('click', (e) => {
      const isMobile = window.innerWidth <= 768;
      if (isMobile) {
        // Mobile: toggle sidebar
        const current = State.get('sidebarOpen');
        State.set('sidebarOpen', !current);
      } else {
        // Desktop: toggle dropdown
        e.stopPropagation();
        if (dropdown) {
          const isVisible = dropdown.style.display === 'block';
          dropdown.style.display = isVisible ? 'none' : 'block';
        }
      }
    });

    // Click outside to close dropdown (desktop only)
    document.addEventListener('click', () => {
      if (window.innerWidth > 768 && dropdown) {
        dropdown.style.display = 'none';
      }
    });

    // New chat button
    document.querySelector('.sage-new-chat-btn')?.addEventListener('click', () => {
      SessionManager.createSession();
      Toast.success('新会话已创建');
    });

    // Settings button
    document.querySelector('.sage-settings-btn')?.addEventListener('click', () => {
      State.set('settingsOpen', true);
    });
  },

  render() {
    const sessions = State.get('sessions');
    const currentId = State.get('currentSessionId');

    if (sessions.length === 0) {
      this.listElement.innerHTML = `
        <div class="sage-session-empty">
          <div style="font-size: 32px; margin-bottom: 8px;">💬</div>
          <div>暂无会话</div>
          <div style="font-size: 12px; margin-top: 4px;">点击上方按钮创建新会话</div>
        </div>
      `;
      return;
    }

    this.listElement.innerHTML = sessions.map(session => `
      <div class="sage-session-item ${session.id === currentId ? 'sage-session-item--active' : ''}"
           data-id="${session.id}">
        <span class="sage-session-icon">💬</span>
        <div class="sage-session-info">
          <span class="sage-session-title" title="${this.escapeHtml(session.title)}">${this.escapeHtml(session.title)}</span>
          <span class="sage-session-time">${Utils.formatTime(session.latestTime || session.createTime)}</span>
        </div>
        <div class="sage-session-actions">
          <button class="sage-session-action sage-session-action--rename" title="重命名">✏️</button>
          <button class="sage-session-action sage-session-action--delete" title="删除">🗑️</button>
        </div>
      </div>
    `).join('');

    // Bind item events
    this.listElement.querySelectorAll('.sage-session-item').forEach(item => {
      const id = item.dataset.id;

      // Click to switch
      item.addEventListener('click', (e) => {
        if (e.target.closest('.sage-session-action')) return;
        State.set('currentSessionId', id);
        State.set('sidebarOpen', false);
      });

      // Rename
      item.querySelector('.sage-session-action--rename')?.addEventListener('click', async () => {
        const session = sessions.find(s => s.id === id);
        if (session) {
          const newTitle = await Modal.prompt('输入新的会话名称:', '重命名会话');
          if (newTitle) {
            SessionManager.renameSession(id, newTitle);
            Toast.success('已重命名');
          }
        }
      });

      // Delete
      item.querySelector('.sage-session-action--delete')?.addEventListener('click', async () => {
        const confirmed = await Modal.confirm('确定要删除这个会话吗？');
        if (confirmed) {
          const success = await SessionManager.deleteSession(id);
          if (success) {
            Toast.success('已删除');
          } else {
            Toast.error('删除失败，请重试');
          }
        }
      });
    });
  },

  escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
  }
};

// ===== Chat Component =====
const Chat = {
  messagesContainer: null,
  input: null,
  inputBox: null,
  pendingContainer: null,

  init() {
    this.messagesContainer = document.querySelector('.sage-messages');
    this.input = document.querySelector('.sage-textarea');
    this.inputBox = document.querySelector('.sage-input-box');
    this.pendingContainer = document.querySelector('.sage-input-pending');
    this.sendBtn = document.querySelector('.sage-send-btn');

    State.subscribe('currentSessionId', (id) => this.onSessionChange(id));
    State.subscribe('isLoading', (loading) => this.renderLoading(loading));
    State.subscribe('pendingImages', () => this.renderPendingImages());

    this.bindEvents();
    // 不在这里调用 render()，等会话加载完成后由 onSessionChange 触发
    this.renderEmptyState();

    // 初始化发送按钮状态
    this.updateSendButton();

    // 聚焦输入框
    this.input?.focus();
  },

  updateSendButton() {
    const text = this.input?.value?.trim() || '';
    const pending = State.get('pendingImages') || [];
    const loading = State.get('isLoading');
    if (this.sendBtn) {
      this.sendBtn.disabled = (!text && pending.length === 0) || loading;
    }
  },

  bindEvents() {
    // Input handling
    this.input?.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey && !e.ctrlKey && !e.metaKey) {
        e.preventDefault();
        this.sendMessage();
      }
    });

    this.input?.addEventListener('input', () => {
      this.input.style.height = 'auto';
      this.input.style.height = Math.min(this.input.scrollHeight, 200) + 'px';
      this.updateSendButton();
    });

    // File upload
    document.querySelector('.sage-upload-btn')?.addEventListener('click', () => {
      const input = document.createElement('input');
      input.type = 'file';
      input.accept = 'image/*';
      input.onchange = (e) => this.handleFile(e.target.files[0]);
      input.click();
    });

    // Paste handling
    this.input?.addEventListener('paste', (e) => {
      const items = e.clipboardData?.items;
      if (!items) return;

      for (const item of items) {
        if (item.type.startsWith('image/')) {
          e.preventDefault();
          const file = item.getAsFile();
          if (file) this.handleFile(file);
        }
      }
    });

    // Send button
    this.sendBtn?.addEventListener('click', () => this.sendMessage());

    // Click on input box to focus textarea
    this.inputBox?.addEventListener('click', (e) => {
      // Don't focus if clicking on buttons
      if (e.target.closest('button')) return;
      this.input?.focus();
    });

    // Stop button
    document.querySelector('.sage-stop-btn')?.addEventListener('click', () => {
      const controller = State.get('abortController');
      if (controller) {
        controller.abort();
        State.set('abortController', null);
      }
    });

    // Quick suggestions (bind after render)
    this.bindQuickSuggestions();
  },

  bindQuickSuggestions() {
    document.querySelectorAll('.sage-suggestion').forEach(btn => {
      btn.addEventListener('click', () => {
        const text = btn.dataset.text;
        this.input.value = text;
        this.input.style.height = 'auto';
        this.input.style.height = Math.min(this.input.scrollHeight, 200) + 'px';
        this.input.focus();
        this.updateSendButton();
      });
    });
  },

  async handleFile(file) {
    if (!file?.type.startsWith('image/')) {
      Toast.warning('请上传图片文件');
      return;
    }

    State.set('isLoading', true);
    const result = await API.uploadImage(file);
    State.set('isLoading', false);

    if (result.success) {
      const pending = State.get('pendingImages');
      State.set('pendingImages', [...pending, { url: result.url, file }]);
    } else {
      Toast.error(result.error);
    }
  },

  removePendingImage(index) {
    const pending = State.get('pendingImages');
    pending.splice(index, 1);
    State.set('pendingImages', [...pending]);
  },

  renderPendingImages() {
    if (!this.pendingContainer) return;

    const pending = State.get('pendingImages') || [];

    if (pending.length === 0) {
      this.pendingContainer.style.display = 'none';
      this.pendingContainer.innerHTML = '';
      return;
    }

    this.pendingContainer.style.display = 'flex';
    this.pendingContainer.innerHTML = pending.map((img, i) => `
      <div class="sage-pending-image">
        <img src="${img.url}" alt="预览图片">
        <span class="sage-pending-image-remove" data-index="${i}">×</span>
      </div>
    `).join('');

    this.pendingContainer.querySelectorAll('.sage-pending-image-remove').forEach(btn => {
      btn.addEventListener('click', () => this.removePendingImage(parseInt(btn.dataset.index)));
    });

    // 更新发送按钮状态
    this.updateSendButton();
  },

  async onSessionChange(sessionId) {
    if (!sessionId) {
      this.render();
      return;
    }

    const sessions = State.get('sessions');
    const session = sessions.find(s => s.id === sessionId);

    // 如果消息未加载，从后端获取
    if (session && session.messages.length === 0) {
      this.messagesContainer.innerHTML = '<div class="sage-empty"><div class="sage-empty-logo">⏳</div><div>加载消息中...</div></div>';
      await SageCore.SessionManager.loadSessionMessages(sessionId);
    }

    this.render();
  },

  render() {
    const sessions = State.get('sessions');
    const currentId = State.get('currentSessionId');
    const session = sessions.find(s => s.id === currentId);

    if (!session || session.messages.length === 0) {
      this.renderEmptyState();
      return;
    }

    this.messagesContainer.innerHTML = session.messages.map(msg => this.renderMessage(msg)).join('');

    // Add copy buttons to code blocks
    Markdown.addCopyButtons(this.messagesContainer);

    // Bind attachment clicks
    this.messagesContainer.querySelectorAll('.sage-attachment-preview img').forEach(img => {
      img.addEventListener('click', () => Lightbox.show(img.src));
    });

    // Bind message actions
    this.messagesContainer.querySelectorAll('.sage-message-action--delete').forEach(btn => {
      btn.addEventListener('click', async () => {
        const confirmed = await Modal.confirm('确定要删除这条消息吗？');
        if (confirmed) {
          SessionManager.deleteMessage(currentId, btn.dataset.id);
        }
      });
    });

    this.messagesContainer.querySelectorAll('.sage-retry-btn').forEach(btn => {
      btn.addEventListener('click', () => this.retryMessage(btn.dataset.id));
    });

    this.scrollToBottom();
  },

  renderMessage(msg) {
    const isUser = msg.role === 'user';
    const isError = Utils.isErrorContent(msg.content);
    const images = Utils.extractImages(msg.content);
    const text = Utils.extractText(msg.content);

    let attachmentsHtml = '';
    if (images.length > 0) {
      attachmentsHtml = `
        <div class="sage-message-attachments">
          ${images.map(img => `
            <div class="sage-attachment">
              <div class="sage-attachment-header">
                <span>📎</span>
                <span>${this.escapeHtml(img.name)}</span>
              </div>
              <div class="sage-attachment-preview">
                <img src="${img.url}" alt="${this.escapeHtml(img.name)}">
              </div>
            </div>
          `).join('')}
        </div>
      `;
    }

    return `
      <div class="sage-message ${isUser ? 'sage-message--user' : ''} ${isError ? 'sage-message--error' : ''}">
        <div class="sage-message-avatar">${isUser ? '👤' : '🧙‍♂️'}</div>
        <div class="sage-message-content">
          <div class="sage-message-bubble">
            ${text ? Markdown.render(text) : ''}
            ${attachmentsHtml}
            ${isError ? `<button class="sage-retry-btn" data-id="${msg.id}">🔄 重试</button>` : ''}
          </div>
          <div class="sage-message-actions">
            <span class="sage-message-action">${Utils.formatTime(msg.time)}</span>
            <span class="sage-message-action sage-message-action--delete" data-id="${msg.id}">删除</span>
          </div>
        </div>
      </div>
    `;
  },

  renderEmptyState() {
    this.messagesContainer.innerHTML = `
      <div class="sage-empty">
        <div class="sage-empty-logo">🧙‍♂️</div>
        <div class="sage-empty-title">Sage</div>
        <div class="sage-empty-subtitle">你的智能助手，随时为你解答问题、编写代码、分析数据</div>
        <div class="sage-suggestions">
          <div class="sage-suggestion" data-text="你好，请介绍一下自己">👋 你好，请介绍一下自己</div>
          <div class="sage-suggestion" data-text="帮我写一段Python代码">💻 帮我写一段Python代码</div>
          <div class="sage-suggestion" data-text="解释一下什么是机器学习">🧠 解释什么是机器学习</div>
          <div class="sage-suggestion" data-text="总结这篇文章">📝 总结这篇文章</div>
        </div>
      </div>
    `;

    // Re-bind suggestion clicks
    this.bindQuickSuggestions();
  },

  renderLoading(loading) {
    const existing = this.messagesContainer.querySelector('.sage-typing-indicator');
    if (existing) existing.remove();

    if (loading) {
      const typing = document.createElement('div');
      typing.className = 'sage-message sage-typing-indicator';
      typing.innerHTML = `
        <div class="sage-message-avatar">🧙‍♂️</div>
        <div class="sage-message-content">
          <div class="sage-message-bubble">
            <div class="sage-typing">
              <div class="sage-typing-dots">
                <span class="sage-typing-dot"></span>
                <span class="sage-typing-dot"></span>
                <span class="sage-typing-dot"></span>
              </div>
              <span class="sage-typing-text">思考中...</span>
            </div>
          </div>
        </div>
      `;
      this.messagesContainer.appendChild(typing);
      this.scrollToBottom();
    }
  },

  async sendMessage() {
    const text = this.input.value.trim();
    const pending = State.get('pendingImages');

    if ((!text && pending.length === 0) || State.get('isLoading')) return;

    let fullContent = text;
    if (pending.length > 0) {
      const imageMd = pending.map(img => `![图片](${img.url})`).join('\n');
      fullContent = fullContent ? `${fullContent}\n${imageMd}` : imageMd;
    }

    // Add user message
    SessionManager.addMessage(State.get('currentSessionId'), {
      role: 'user',
      content: fullContent
    });

    // Update session title if first message
    SessionManager.updateSessionTitle(State.get('currentSessionId'), fullContent);

    // Clear input
    this.input.value = '';
    this.input.style.height = 'auto';
    State.set('pendingImages', []);

    // 立即渲染用户消息
    this.render();
    this.scrollToBottom();

    // Call API
    await this.callAgent(fullContent);
  },

  async callAgent(content) {
    State.set('isLoading', true);
    const controller = new AbortController();
    State.set('abortController', controller);

    // 流式输出状态
    let streamingContent = '';
    const sessionId = State.get('currentSessionId');

    const result = await API.chatStream(content, sessionId, {
      onToken: (token) => {
        streamingContent += token;
        // 实时更新流式内容
        this.updateStreamingMessage(streamingContent);
      },
      onToolStart: (tool, input) => {
        this.showToolStatus(`🔧 正在调用 ${tool}...`);
      },
      onToolEnd: (tool, output) => {
        this.showToolStatus(`✅ ${tool} 完成`);
      },
      onComplete: () => {
        // 保存最终回复
        if (streamingContent) {
          SessionManager.addMessage(sessionId, {
            role: 'assistant',
            content: streamingContent
          });
        }
        State.set('isLoading', false);
        State.set('abortController', null);
        this.hideToolStatus();
        this.render();
      },
      onError: (err) => {
        SessionManager.addMessage(sessionId, {
          role: 'assistant',
          content: API.getErrorMessage(err)
        });
        State.set('isLoading', false);
        State.set('abortController', null);
        this.hideToolStatus();
        this.render();
      }
    }, controller.signal);

    // 如果流式失败，回退到普通调用
    if (!result.success && result.error !== 'cancelled') {
      State.set('isLoading', true);
      const fallbackResult = await API.chat(content, sessionId, controller.signal);
      State.set('isLoading', false);

      if (fallbackResult.success) {
        SessionManager.addMessage(sessionId, {
          role: 'assistant',
          content: fallbackResult.data.answer
        });
      } else {
        SessionManager.addMessage(sessionId, {
          role: 'assistant',
          content: API.getErrorMessage(fallbackResult.error)
        });
      }
      this.render();
    }
  },

  async retryMessage(msgId) {
    const sessions = State.get('sessions');
    const currentId = State.get('currentSessionId');
    const session = sessions.find(s => s.id === currentId);
    if (!session || State.get('isLoading')) return;

    const errorIdx = session.messages.findIndex(m => m.id === msgId);
    if (errorIdx === -1) return;

    let userIdx = errorIdx - 1;
    while (userIdx >= 0 && session.messages[userIdx].role !== 'user') {
      userIdx--;
    }
    if (userIdx < 0) return;

    const content = session.messages[userIdx].content;
    session.messages.splice(errorIdx, 1);
    State.set('sessions', [...sessions]);
    SessionManager.save();

    await this.callAgent(content);
  },

  scrollToBottom() {
    setTimeout(() => {
      this.messagesContainer.scrollTo({
        top: this.messagesContainer.scrollHeight,
        behavior: 'smooth'
      });
    }, 50);
  },

  updateStreamingMessage(content) {
    // 更新流式消息显示
    let streamingEl = this.messagesContainer.querySelector('.sage-streaming');
    if (!streamingEl) {
      // 创建流式消息容器
      streamingEl = document.createElement('div');
      streamingEl.className = 'sage-message sage-message--assistant sage-streaming';
      streamingEl.innerHTML = `
        <div class="sage-avatar">🧙‍♂️</div>
        <div class="sage-bubble">
          <div class="sage-text"></div>
        </div>
      `;
      this.messagesContainer.appendChild(streamingEl);
    }
    // 更新内容
    const textEl = streamingEl.querySelector('.sage-text');
    if (textEl) {
      textEl.textContent = content;
    }
    this.scrollToBottom();
  },

  showToolStatus(status) {
    let statusEl = this.messagesContainer.querySelector('.sage-tool-status');
    if (!statusEl) {
      statusEl = document.createElement('div');
      statusEl.className = 'sage-tool-status';
      statusEl.style.cssText = 'font-size:12px;color:#909399;padding:8px 12px;';
      const streamingEl = this.messagesContainer.querySelector('.sage-streaming');
      if (streamingEl) {
        streamingEl.querySelector('.sage-bubble').prepend(statusEl);
      }
    }
    statusEl.textContent = status;
  },

  hideToolStatus() {
    const statusEl = this.messagesContainer.querySelector('.sage-tool-status');
    if (statusEl) statusEl.remove();
    const streamingEl = this.messagesContainer.querySelector('.sage-streaming');
    if (streamingEl) streamingEl.remove();
  },

  escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
  }
};

// ===== Settings Panel =====
const Settings = {
  element: null,

  init() {
    this.element = document.querySelector('.sage-settings');

    State.subscribe('settingsOpen', (open) => {
      this.element.style.display = open ? 'flex' : 'none';
      if (open) {
        // 直接加载 MCP 列表（无需密码）
        this.loadMcpServers();
      }
    });

    State.subscribe('settingsTab', (tab) => {
      this.element.querySelectorAll('.sage-settings-tab').forEach(el => {
        el.classList.toggle('sage-settings-tab--active', el.dataset.tab === tab);
      });
      this.element.querySelectorAll('.sage-settings-pane').forEach(el => {
        el.classList.toggle('hidden', el.dataset.pane !== tab);
      });
    });

    State.subscribe('mcpServers', () => {
      this.renderMcpList();
    });

    this.bindEvents();
  },

  bindEvents() {
    // Close on overlay click
    this.element?.querySelector('.sage-settings-overlay')?.addEventListener('click', () => {
      State.set('settingsOpen', false);
    });

    // Close button
    this.element?.querySelector('.sage-settings-close')?.addEventListener('click', () => {
      State.set('settingsOpen', false);
    });

    // Tab switching
    this.element?.querySelectorAll('.sage-settings-tab').forEach(tab => {
      tab.addEventListener('click', () => {
        State.set('settingsTab', tab.dataset.tab);
      });
    });

    // Add MCP
    this.element?.querySelector('.sage-mcp-add-btn')?.addEventListener('click', () => this.showAddMcpModal());
  },

  // 请求管理员密码（用于添加/删除操作）
  async requireAdminPassword() {
    // 先尝试使用保存的密码
    const savedPassword = SageCore.Storage.get('sage_mcp_pwd');
    if (savedPassword) {
      window.SageMCP.setPassword(savedPassword);
      return savedPassword;
    }

    // 没有保存的密码，弹出输入框
    const password = await Modal.prompt('请输入管理员密码以执行此操作:', '管理员验证');
    if (password) {
      window.SageMCP.setPassword(password);
      SageCore.Storage.set('sage_mcp_pwd', password);
      return password;
    }
    return null;
  },

  async showAddMcpModal() {
    // 先验证密码
    const password = await this.requireAdminPassword();
    if (!password) {
      Toast.warning('需要管理员密码');
      return;
    }

    // 使用自定义模态框以支持条件渲染
    const result = await this.showMcpFormModal();

    if (result) {
      try {
        const config = {
          name: result.name,
          transport_type: result.transport_type
        };

        if (result.transport_type === 'stdio') {
          config.command = result.command;
          if (result.args && result.args.trim()) {
            config.args = result.args.trim().split(/\s+/);
          } else {
            config.args = [];
          }
        } else {
          // SSE 或 streamable-http 远程模式
          config.url = result.url;
          config.command = 'remote';
          if (result.headers) {
            config.headers = result.headers;
          }
        }

        await window.SageMCP.create(config);
        Toast.success('MCP 服务添加成功');
        await this.loadMcpServers();
      } catch (e) {
        const msg = e.response?.data?.detail || '添加失败';
        if (e.response?.status === 401 || e.response?.status === 403) {
          SageCore.Storage.remove('sage_mcp_pwd');
          Toast.error('密码无效，请重新验证');
        } else {
          Toast.error(msg);
        }
      }
    }
  },

  showMcpFormModal() {
    return new Promise((resolve) => {
      const overlay = document.createElement('div');
      overlay.className = 'sage-modal-overlay';

      overlay.innerHTML = `
        <div class="sage-modal sage-modal--form">
          <div class="sage-modal-title">添加 MCP 服务</div>
          <div class="sage-modal-body">
            <form class="sage-form">
              <div class="sage-form-field">
                <label class="sage-form-label">服务名称 *</label>
                <input type="text" class="sage-form-input" name="name" placeholder="例如: fetch, filesystem" required>
              </div>

              <div class="sage-form-field">
                <label class="sage-form-label">传输类型</label>
                <div class="sage-radio-group">
                  <label class="sage-radio-item">
                    <input type="radio" name="transport_type" value="stdio" checked>
                    <span class="sage-radio-label">stdio (本地命令)</span>
                  </label>
                  <label class="sage-radio-item">
                    <input type="radio" name="transport_type" value="sse">
                    <span class="sage-radio-label">SSE (远程服务)</span>
                  </label>
                  <label class="sage-radio-item">
                    <input type="radio" name="transport_type" value="streamable-http">
                    <span class="sage-radio-label">Streamable HTTP (公网标准)</span>
                  </label>
                </div>
              </div>

              <div class="mcp-stdio-fields">
                <div class="sage-form-field">
                  <label class="sage-form-label">执行命令 *</label>
                  <input type="text" class="sage-form-input" name="command" placeholder="例如: npx">
                </div>
                <div class="sage-form-field">
                  <label class="sage-form-label">参数（空格分隔）</label>
                  <input type="text" class="sage-form-input" name="args" placeholder="例如: -y mcp-fetch-server">
                </div>
              </div>

              <div class="mcp-remote-fields" style="display: none;">
                <div class="sage-form-field">
                  <label class="sage-form-label">URL *</label>
                  <input type="text" class="sage-form-input" name="url" placeholder="例如: https://lizhiqi.site/mcp">
                </div>
                <div class="sage-form-field">
                  <label class="sage-form-label">认证 Headers (JSON)</label>
                  <input type="text" class="sage-form-input" name="headers" placeholder='{"Authorization": "Bearer xxx"}'>
                  <span class="sage-form-hint" style="font-size: 12px; color: var(--sage-text-secondary);">可选，用于认证远程 MCP 服务</span>
                </div>
              </div>
            </form>
          </div>
          <div class="sage-modal-actions">
            <button class="sage-btn sage-btn--secondary" data-action="cancel">取消</button>
            <button class="sage-btn sage-btn--primary" data-action="submit">添加</button>
          </div>
        </div>
      `;

      document.body.appendChild(overlay);

      const stdioFields = overlay.querySelector('.mcp-stdio-fields');
      const remoteFields = overlay.querySelector('.mcp-remote-fields');
      const radios = overlay.querySelectorAll('input[name="transport_type"]');

      // 传输类型切换
      radios.forEach(radio => {
        radio.addEventListener('change', (e) => {
          if (e.target.value === 'stdio') {
            stdioFields.style.display = 'block';
            remoteFields.style.display = 'none';
          } else {
            stdioFields.style.display = 'none';
            remoteFields.style.display = 'block';
          }
        });
      });

      const cleanup = (result) => {
        overlay.style.opacity = '0';
        setTimeout(() => overlay.remove(), 200);
        resolve(result);
      };

      const getFormData = () => {
        const form = overlay.querySelector('form');
        const formData = new FormData(form);
        const data = {};
        formData.forEach((value, key) => {
          data[key] = value;
        });
        return data;
      };

      overlay.addEventListener('click', (e) => {
        if (e.target === overlay) cleanup(null);
      });

      overlay.querySelector('[data-action="cancel"]').addEventListener('click', () => cleanup(null));
      overlay.querySelector('[data-action="submit"]').addEventListener('click', (e) => {
        e.preventDefault();
        const data = getFormData();

        // 验证必填字段
        if (!data.name?.trim()) {
          Toast.warning('请输入服务名称');
          return;
        }
        if (data.transport_type === 'stdio' && !data.command?.trim()) {
          Toast.warning('请输入执行命令');
          return;
        }
        if ((data.transport_type === 'sse' || data.transport_type === 'streamable-http') && !data.url?.trim()) {
          Toast.warning('请输入 URL');
          return;
        }
        // 验证 headers JSON 格式
        if (data.headers?.trim()) {
          try {
            JSON.parse(data.headers);
          } catch (e) {
            Toast.warning('Headers JSON 格式错误');
            return;
          }
        }

        // 将 headers 字符串转换为对象
        if (data.headers?.trim()) {
          data.headers = JSON.parse(data.headers);
        } else {
          data.headers = null;
        }

        cleanup(data);
      });

      overlay.querySelector('input[name="name"]').focus();
    });
  },

  async loadMcpServers() {
    try {
      if (window.SageMCP) {
        const res = await window.SageMCP.list();
        State.set('mcpServers', res.data || []);
        this.renderMcpList();
      }
    } catch (e) {
      console.error('Failed to load MCP servers:', e);
      State.set('mcpServers', []);
      this.renderMcpList();
    }
  },

  renderMcpList() {
    const servers = State.get('mcpServers');
    const container = this.element?.querySelector('.sage-mcp-list');
    if (!container) return;

    if (servers.length === 0) {
      container.innerHTML = '<div class="text-muted text-center" style="padding: 40px;">暂无 MCP 服务，点击上方"添加"按钮创建</div>';
      return;
    }

    container.innerHTML = servers.map(mcp => {
      const isRunning = mcp.status === 'running' || mcp.status === 'active';
      const toolsList = mcp.tools && mcp.tools.length > 0 ? mcp.tools.join(', ') : '无';

      // 根据传输类型显示不同的连接信息
      const isRemote = mcp.transport_type === 'sse' || mcp.transport_type === 'streamable-http';
      const transportLabel = mcp.transport_type === 'streamable-http'
        ? 'Streamable HTTP'
        : (mcp.transport_type === 'sse' ? 'SSE' : 'stdio');

      const connInfo = isRemote
        ? `<span class="sage-mcp-badge sage-mcp-badge--sse">${transportLabel}</span> ${this.escapeHtml(mcp.url || '')}`
        : `${mcp.command} ${mcp.args?.join(' ') || ''}`;

      return `
        <div class="sage-mcp-item ${isRunning ? 'sage-mcp-item--active' : ''}">
          <div class="sage-mcp-item-header">
            <div class="sage-mcp-item-info">
              <span class="sage-mcp-item-name">${this.escapeHtml(mcp.name)}</span>
              <span class="sage-mcp-item-cmd">${connInfo}</span>
            </div>
            <div class="sage-mcp-item-toggle">
              <label class="sage-switch">
                <input type="checkbox"
                  ${isRunning ? 'checked' : ''}
                  data-mcp-id="${mcp.id}"
                  onchange="this.dispatchEvent(new CustomEvent('mcp-toggle', {detail: {id: '${mcp.id}', enabled: this.checked}}))">
                <span class="sage-switch-slider"></span>
              </label>
            </div>
          </div>

          <div class="sage-mcp-item-body">
            <div class="sage-mcp-item-status">
              <span class="sage-mcp-badge sage-mcp-badge--${mcp.status}">${mcp.status}</span>
              ${mcp.tools_count > 0 ? `<span class="sage-mcp-badge sage-mcp-badge--tools">${mcp.tools_count} 个工具</span>` : ''}
            </div>
            ${isRunning && mcp.tools?.length > 0 ? `
              <div class="sage-mcp-item-tools">
                <span class="sage-mcp-tools-label">工具:</span>
                ${mcp.tools.map(t => `<code class="sage-mcp-tool-tag">${t}</code>`).join('')}
              </div>
            ` : ''}
            ${mcp.error_message ? `<div class="sage-mcp-item-error">⚠️ ${mcp.error_message}</div>` : ''}
          </div>

          <div class="sage-mcp-item-footer">
            <button class="sage-btn sage-btn--sm sage-btn--ghost" data-action="edit" data-id="${mcp.id}" title="编辑配置">
              ✏️ 编辑
            </button>
            <button class="sage-btn sage-btn--sm sage-btn--ghost sage-btn--danger" data-action="delete" data-id="${mcp.id}" title="删除">
              🗑️ 删除
            </button>
          </div>
        </div>
      `;
    }).join('');

    // Bind toggle events
    container.querySelectorAll('input[data-mcp-id]').forEach(toggle => {
      toggle.addEventListener('mcp-toggle', (e) => {
        const { id, enabled } = e.detail;
        this.handleMcpToggle(id, enabled);
      });
    });

    // Bind action buttons
    container.querySelectorAll('[data-action]').forEach(btn => {
      btn.addEventListener('click', () => this.handleMcpAction(btn.dataset.action, btn.dataset.id));
    });
  },

  async handleMcpToggle(id, enabled) {
    try {
      if (enabled) {
        Toast.info('正在启动...');
        await window.SageMCP.start(id);
        Toast.success('MCP 已启动');
      } else {
        Toast.info('正在停止...');
        await window.SageMCP.stop(id);
        Toast.success('MCP 已停止');
      }
      await this.loadMcpServers();
    } catch (e) {
      const msg = e.response?.data?.detail || '操作失败';
      Toast.error(msg);
      // Reset toggle state
      await this.loadMcpServers();
    }
  },

  async handleMcpAction(action, id) {
    try {
      if (action === 'edit') {
        await this.showEditMcpModal(id);
      } else if (action === 'delete') {
        // 先验证密码
        const password = await this.requireAdminPassword();
        if (!password) {
          Toast.warning('需要管理员密码');
          return;
        }

        const confirmed = await Modal.confirm('确定要删除这个 MCP 服务吗？', '删除确认');
        if (confirmed) {
          try {
            await window.SageMCP.delete(id);
            Toast.success('已删除');
            await this.loadMcpServers();
          } catch (e) {
            if (e.response?.status === 401 || e.response?.status === 403) {
              SageCore.Storage.remove('sage_mcp_pwd');
              Toast.error('密码无效，请重新验证');
            } else {
              Toast.error('删除失败');
            }
          }
        }
      }
    } catch (e) {
      Toast.error('操作失败');
    }
  },

  async showEditMcpModal(id) {
    const servers = State.get('mcpServers');
    const mcp = servers.find(s => s.id === id);
    if (!mcp) {
      Toast.error('MCP 配置不存在');
      return;
    }

    const data = await Modal.form({
      title: '编辑 MCP 配置',
      submitText: '保存',
      fields: [
        { name: 'name', label: '服务名称', type: 'text', placeholder: mcp.name, required: true },
        { name: 'command', label: '执行命令', type: 'text', placeholder: mcp.command, required: true },
        { name: 'args', label: '参数（空格分隔）', type: 'text', placeholder: mcp.args?.join(' ') || '' },
      ]
    });

    if (data) {
      try {
        // 目前 API 不支持 PUT 更新，需要先删除再创建
        // 或者我们需要添加 update API
        Toast.warning('编辑功能开发中，暂请删除后重新添加');
      } catch (e) {
        Toast.error('保存失败');
      }
    }
  },

  escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
  }
};

// ===== Memory Visualization =====
const MemoryViz = {
  data: null,
  network: null,  // vis.js Network实例
  panel: null,
  initialized: false,
  selectedMemoryKey: null,
  contextMenu: null,

  async init() {
    this.panel = document.querySelector('.sage-memory-panel');
    if (!this.panel) return;

    this.bindPanelEvents();
    this.initialized = true;
  },

  bindPanelEvents() {
    document.querySelector('.sage-memory-btn')?.addEventListener('click', () => this.open());
    this.panel.querySelector('.sage-memory-panel-overlay')?.addEventListener('click', () => this.close());
    this.panel.querySelector('.sage-memory-panel-close')?.addEventListener('click', () => this.close());
    this.panel.querySelector('.sage-memory-refresh')?.addEventListener('click', () => this.load());

    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && this.panel.style.display === 'flex') {
        this.close();
      }
    });

    // 点击其他地方关闭右键菜单
    document.addEventListener('click', (e) => {
      if (this.contextMenu && !this.contextMenu.contains(e.target)) {
        this.hideContextMenu();
      }
    });
  },

  open() {
    this.panel.style.display = 'flex';
    this.load();
  },

  close() {
    this.panel.style.display = 'none';
    this.hideContextMenu();
    // 销毁网络实例
    if (this.network) {
      this.network.destroy();
      this.network = null;
    }
  },

  async load() {
    const listContainer = this.panel.querySelector('.sage-memory-list');
    const graphContainer = this.panel.querySelector('.sage-memory-canvas-wrapper');

    if (!listContainer || !graphContainer) return;

    try {
      listContainer.innerHTML = '<div class="sage-memory-loading">Loading...</div>';
      graphContainer.innerHTML = '<div class="sage-memory-loading">Loading...</div>';

      const statsRes = await axios.get('/sage/api/v1/memory-viz/stats');
      this.renderStats(statsRes.data);

      // 使用新的 /graph 端点获取节点和边数据
      const graphRes = await axios.get('/sage/api/v1/memory-viz/graph', {
        params: { similarity_threshold: 0.78, top_k: 3 }
      });

      this.data = graphRes.data;

      // 渲染左侧列表
      this.renderMemoryList();

      // 渲染右侧图谱
      this.renderGraph();

    } catch (e) {
      console.error('MemoryViz: load error', e);
      if (e.response?.status === 400) {
        listContainer.innerHTML = `
          <div class="sage-memory-empty">
            <div>Not enough memories</div>
            <div style="font-size: 12px; margin-top: 8px;">At least 3 memories required</div>
          </div>
        `;
        graphContainer.innerHTML = '<div class="sage-memory-empty">No data</div>';
      } else {
        listContainer.innerHTML = `<div class="sage-memory-empty">Load failed</div>`;
        graphContainer.innerHTML = `<div class="sage-memory-empty">Error: ${e.message || 'unknown'}</div>`;
      }
    }
  },

  renderMemoryList() {
    const container = this.panel.querySelector('.sage-memory-list');
    if (!container || !this.data) return;

    const typeColors = {
      preference: '#10b981',
      entity: '#6366f1',
      fact: '#f59e0b',
      event: '#ec4899',
      unknown: '#6b7280'
    };

    // 按时间排序（从新到旧）
    const sortedNodes = [...this.data.nodes].sort((a, b) => {
      const dateA = new Date(a.created_at || 0);
      const dateB = new Date(b.created_at || 0);
      return dateB - dateA;
    });

    container.innerHTML = sortedNodes.map(node => {
      const color = typeColors[node.type] || typeColors.unknown;
      const date = node.created_at ? new Date(node.created_at) : null;
      const dateStr = date ? date.toLocaleDateString('zh-CN', { month: 'short', day: 'numeric' }) : '';

      return `
        <div class="sage-memory-item" data-key="${this.escapeHtml(node.memory_key)}">
          <div class="sage-memory-item-header">
            <span class="sage-memory-item-type" style="background: ${color}22; color: ${color};">${node.type}</span>
            <span class="sage-memory-item-date">${dateStr}</span>
          </div>
          <div class="sage-memory-item-content">${this.escapeHtml(node.content)}</div>
          <div class="sage-memory-item-meta">Confidence: ${(node.confidence * 100).toFixed(0)}%</div>
        </div>
      `;
    }).join('');

    // 绑定点击和右键事件
    container.querySelectorAll('.sage-memory-item').forEach(item => {
      item.addEventListener('click', () => {
        this.selectMemory(item.dataset.key, item);
      });

      item.addEventListener('contextmenu', (e) => {
        e.preventDefault();
        this.showContextMenu(e.clientX, e.clientY, item.dataset.key);
      });
    });
  },

  renderGraph() {
    const container = this.panel.querySelector('.sage-memory-canvas-wrapper');
    if (!container || !this.data) return;

    // 清空容器
    container.innerHTML = '';

    // 获取聚类颜色映射
    const clusterColors = {};
    this.data.clusters.forEach(c => {
      clusterColors[c.id] = c.color;
    });

    const typeColors = {
      preference: '#10b981',
      entity: '#6366f1',
      fact: '#f59e0b',
      event: '#ec4899',
      unknown: '#6b7280'
    };

    const typeIcons = {
      preference: '💚',
      entity: '🔵',
      fact: '🟡',
      event: '🩷',
      unknown: '⚪'
    };

    // 格式化关键词：超过4字换行
    const formatKeyword = (text) => {
      const keyword = text || '';
      if (keyword.length <= 4) return keyword;
      // 每4个字换行，最多2行
      const line1 = keyword.slice(0, 4);
      const line2 = keyword.slice(4, 8);
      return line2 ? `${line1}\n${line2}` : line1;
    };

    // 创建节点数据集 - 固定大小椭圆节点
    const nodes = new vis.DataSet(this.data.nodes.map(node => {
      const clusterColor = clusterColors[node.cluster] || '#6b7280';
      const typeColor = typeColors[node.type] || typeColors.unknown;
      const rawKeyword = node.keyword || node.content.slice(0, 8);
      const keyword = formatKeyword(rawKeyword);
      const isMultiLine = keyword.includes('\n');

      return {
        id: node.memory_key,
        label: keyword,  // 显示关键词标签
        title: `<div style="padding:4px 8px;">
          <div style="font-weight:600;color:${typeColor};margin-bottom:4px;">${typeIcons[node.type] || ''} ${node.type}</div>
          <div style="color:#fff;margin-bottom:4px;max-width:240px;">${node.content}</div>
          <div style="color:#888;font-size:11px;">Confidence: ${(node.confidence * 100).toFixed(0)}%</div>
        </div>`,
        group: node.cluster,
        color: {
          background: clusterColor,
          border: typeColor,
          highlight: { background: '#ffffff', border: clusterColor, borderWidth: 3 },
          hover: { background: clusterColor, border: '#ffffff' }
        },
        font: { color: '#ffffff', size: 12, face: 'Inter', bold: 'bold', strokeWidth: 3, strokeColor: '#1a1a2e' },
        shape: 'ellipse',
        widthConstraint: 60,
        heightConstraint: isMultiLine ? 55 : 40,  // 多行时增加高度
        borderWidth: 3,
        shadow: { enabled: true, color: 'rgba(0,0,0,0.2)', size: 6 }
      };
    }));

    // 创建边数据集 - 更细更透明
    const edges = new vis.DataSet(this.data.edges.map(edge => ({
      from: edge.source,
      to: edge.target,
      width: 1 + edge.similarity * 2,
      color: {
        color: `rgba(150,150,180,${edge.similarity * 0.4})`,
        highlight: '#6366f1',
        hover: '#818cf8'
      },
      smooth: { type: 'continuous', roundness: 0.3 },
      title: `Similarity: ${(edge.similarity * 100).toFixed(0)}%`
    })));

    // vis.js 配置 - 固定节点大小
    const options = {
      nodes: {
        shape: 'ellipse',
        scaling: {
          min: 1,
          max: 1,
          label: { enabled: false }
        }
      },
      edges: {
        smooth: { type: 'continuous' }
      },
      layout: {
        improvedLayout: true,
        randomSeed: 42
      },
      physics: {
        enabled: true,
        stabilization: { iterations: 200 },
        barnesHut: {
          gravitationalConstant: -4000,
          centralGravity: 0.2,
          springLength: 200,
          springConstant: 0.02,
          damping: 0.15
        }
      },
      interaction: {
        hover: true,
        tooltipDelay: 150,
        zoomView: true,
        dragView: true
      }
    };

    // 创建网络
    this.network = new vis.Network(container, { nodes, edges }, options);

    // 绑定事件
    this.network.on('click', params => {
      if (params.nodes.length > 0) {
        const nodeId = params.nodes[0];
        const item = this.panel.querySelector(`.sage-memory-item[data-key="${nodeId}"]`);
        this.selectMemory(nodeId, item);
      }
    });

    this.network.on('doubleClick', params => {
      if (params.nodes.length > 0) {
        this.network.focus(params.nodes[0], { scale: 1.5, animation: true });
      }
    });

    // 渲染图例
    this.renderLegend();
  },

  selectMemory(key, element) {
    // 更新列表选中状态
    this.panel.querySelectorAll('.sage-memory-item').forEach(el => {
      el.classList.remove('sage-memory-item--selected');
    });
    if (element) {
      element.classList.add('sage-memory-item--selected');
    }
    this.selectedMemoryKey = key;

    // 在图谱中高亮节点
    if (this.network) {
      this.network.selectNodes([key]);
      this.network.focus(key, { scale: 1.2, animation: true });
    }
  },

  showContextMenu(x, y, memoryKey) {
    this.hideContextMenu();

    this.contextMenu = document.createElement('div');
    this.contextMenu.className = 'sage-memory-context-menu';
    this.contextMenu.innerHTML = `
      <div class="sage-memory-context-item sage-memory-context-item--danger" data-action="delete">
        🗑️ Delete
      </div>
    `;

    document.body.appendChild(this.contextMenu);

    this.contextMenu.style.left = x + 'px';
    this.contextMenu.style.top = y + 'px';

    const rect = this.contextMenu.getBoundingClientRect();
    if (rect.right > window.innerWidth) {
      this.contextMenu.style.left = (x - rect.width) + 'px';
    }
    if (rect.bottom > window.innerHeight) {
      this.contextMenu.style.top = (y - rect.height) + 'px';
    }

    this.contextMenu.querySelector('[data-action="delete"]')?.addEventListener('click', () => {
      this.deleteMemory(memoryKey);
    });
  },

  hideContextMenu() {
    if (this.contextMenu) {
      this.contextMenu.remove();
      this.contextMenu = null;
    }
  },

  async deleteMemory(memoryKey) {
    this.hideContextMenu();

    const confirmed = await Modal.confirm('Are you sure you want to delete this memory?', 'Delete Memory');
    if (!confirmed) return;

    try {
      await axios.delete(`/sage/api/v1/memory-viz/memories/${encodeURIComponent(memoryKey)}`);
      Toast.success('Memory deleted');
      await this.load();
    } catch (e) {
      console.error('Delete memory error:', e);
      Toast.error(e.response?.data?.detail || 'Delete failed');
    }
  },

  renderStats(stats) {
    const container = this.panel.querySelector('.sage-memory-panel-stats');
    if (!container) return;

    const types = Object.entries(stats.types || {})
      .map(([type, count]) => `${type}: ${count}`)
      .join(' | ');

    container.innerHTML = `${stats.total} memories` + (types ? ` | ${types}` : '');
  },

  renderLegend() {
    const container = this.panel.querySelector('.sage-memory-legend');
    if (!container || !this.data) return;

    container.innerHTML = this.data.clusters.map(c => `
      <div class="sage-memory-cluster-badge" style="background: ${c.color}22; color: ${c.color}; border: 1px solid ${c.color}44;">
        <span style="width: 8px; height: 8px; border-radius: 50%; background: ${c.color};"></span>
        ${this.escapeHtml(c.label)}
      </div>
    `).join('');
  },

  escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
  }
};

// ===== Export =====
window.SageUI = {
  Theme,
  Toast,
  Modal,
  Lightbox,
  Markdown,
  Sidebar,
  Chat,
  Settings,
  MemoryViz
};