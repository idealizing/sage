/**
 * Sage - Core Module
 * State management, utilities, and core functionality
 */

// ===== State Management =====
const SageState = {
  data: {
    sessions: [],
    currentSessionId: null,
    isLoading: false,
    appReady: false,
    sidebarOpen: false,
    settingsOpen: false,
    settingsTab: 'mcp',
    mcpServers: [],
    mcpAdminVerified: false,
    pendingImages: [],
    theme: 'dark',
    abortController: null
  },

  listeners: new Map(),

  get(key) {
    return this.data[key];
  },

  set(key, value) {
    const oldValue = this.data[key];
    this.data[key] = value;
    this.notify(key, value, oldValue);
  },

  subscribe(key, callback) {
    if (!this.listeners.has(key)) {
      this.listeners.set(key, new Set());
    }
    this.listeners.get(key).add(callback);
    return () => this.listeners.get(key).delete(callback);
  },

  notify(key, value, oldValue) {
    if (this.listeners.has(key)) {
      this.listeners.get(key).forEach(cb => cb(value, oldValue));
    }
  }
};

// ===== Storage =====
const SageStorage = {
  KEYS: {
    SESSIONS: 'sage_sessions',
    THEME: 'sage_theme',
    MCP_PASSWORD: 'sage_mcp_pwd'
  },

  get(key) {
    try {
      const item = localStorage.getItem(key);
      return item ? JSON.parse(item) : null;
    } catch (e) {
      return null;
    }
  },

  set(key, value) {
    localStorage.setItem(key, JSON.stringify(value));
  },

  remove(key) {
    localStorage.removeItem(key);
  }
};

// ===== Utilities =====
const SageUtils = {
  generateId() {
    return `${Date.now().toString(36)}-${Math.random().toString(36).substr(2, 9)}`;
  },

  formatTime(timestamp) {
    if (!timestamp) return '';
    const date = new Date(timestamp);
    // 显示完整时间：年月日时：分
    return date.toLocaleString('zh-CN', {
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit'
    });
  },

  debounce(fn, delay) {
    let timeout;
    return (...args) => {
      clearTimeout(timeout);
      timeout = setTimeout(() => fn(...args), delay);
    };
  },

  throttle(fn, limit) {
    let inThrottle;
    return (...args) => {
      if (!inThrottle) {
        fn(...args);
        inThrottle = true;
        setTimeout(() => inThrottle = false, limit);
      }
    };
  },

  isErrorContent(content) {
    if (!content) return false;
    const errorPatterns = ['请求超时', '发送失败', '无法连接', '❌', '⏱️', '服务器错误'];
    return errorPatterns.some(p => content.includes(p));
  },

  extractText(content) {
    return content ? content.replace(/!\[[^\]]*\]\([^)]+\)/g, '').trim() : '';
  },

  extractImages(content) {
    const images = [];
    const regex = /!\[([^\]]*)\]\(([^)]+)\)/g;
    let match;
    let index = 0;
    while ((match = regex.exec(content)) !== null) {
      images.push({
        name: match[1] || '图片',
        url: match[2],
        key: `img-${index++}`
      });
    }
    return images;
  }
};

// ===== API Client =====
const SageAPI = {
  // 使用 nginx 配置的路径前缀
  baseURL: '/sage',

  async getSessions() {
    try {
      const response = await axios.get(`${this.baseURL}/api/v1/sessions`);
      return { success: true, data: response.data.sessions };
    } catch (error) {
      console.error('Failed to load sessions:', error);
      return { success: false, error: 'load_failed' };
    }
  },

  async getSessionMessages(sessionId) {
    try {
      const response = await axios.get(`${this.baseURL}/api/v1/sessions/${sessionId}/messages`);
      return { success: true, data: response.data.messages };
    } catch (error) {
      console.error('Failed to load session messages:', error);
      return { success: false, error: 'load_failed' };
    }
  },

  async deleteSession(sessionId) {
    try {
      await axios.delete(`${this.baseURL}/api/v1/sessions/${sessionId}`);
      return { success: true };
    } catch (error) {
      console.error('Failed to delete session:', error);
      return { success: false, error: 'delete_failed' };
    }
  },

  async chat(message, sessionId, signal) {
    try {
      const response = await axios.post(
        `${this.baseURL}/api/v1/chat/completions`,
        { message, session_id: sessionId },
        {
          timeout: 300000,
          headers: { 'Content-Type': 'application/json' },
          signal
        }
      );
      return {
        success: true,
        data: {
          answer: response.data.answer || response.data.message || '无响应'
        }
      };
    } catch (error) {
      if (error.name === 'CanceledError' || error.name === 'AbortError') {
        return { success: false, error: 'cancelled' };
      }

      let errorCode = 'unknown';
      if (error.code === 'ECONNABORTED') errorCode = 'timeout';
      else if (error.response) errorCode = `server_${error.response.status}`;
      else if (error.request) errorCode = 'network';

      return { success: false, error: errorCode };
    }
  },

  // SSE 流式调用
  async chatStream(message, sessionId, callbacks, signal) {
    try {
      const response = await fetch(
        `${this.baseURL}/api/v1/chat/completions/stream`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ message, session_id: sessionId }),
          signal
        }
      );

      if (!response.ok) {
        callbacks.onError?.(`服务器错误 (${response.status})`);
        return { success: false, error: `server_${response.status}` };
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';

      while (true) {
        const result = await reader.read();
        if (result.done) break;

        buffer += decoder.decode(result.value, { stream: true });
        const lines = buffer.split('\n\n');
        buffer = lines.pop() || '';

        for (const line of lines) {
          if (!line.startsWith('data: ')) continue;

          const data = line.slice(6);
          if (data === '[DONE]') {
            callbacks.onComplete?.();
            return { success: true };
          }

          try {
            const event = JSON.parse(data);
            switch (event.type) {
              case 'token':
                callbacks.onToken?.(event.content);
                break;
              case 'tool_start':
                callbacks.onToolStart?.(event.tool, event.input);
                break;
              case 'tool_end':
                callbacks.onToolEnd?.(event.tool, event.output);
                break;
              case 'error':
                callbacks.onError?.(event.message);
                break;
            }
          } catch (e) {
            console.error('JSON parse error:', e);
          }
        }
      }

      callbacks.onComplete?.();
      return { success: true };
    } catch (error) {
      if (error.name === 'AbortError') {
        callbacks.onError?.('cancelled');
        return { success: false, error: 'cancelled' };
      }
      callbacks.onError?.('发送失败');
      return { success: false, error: 'unknown' };
    }
  },

  async uploadImage(file) {
    const formData = new FormData();
    formData.append('file', file);

    try {
      const response = await axios.post(
        `${this.baseURL}/api/v1/oss/upload`,
        formData,
        { headers: { 'Content-Type': 'multipart/form-data' } }
      );
      return { success: true, url: response.data.data.url };
    } catch (error) {
      console.error('Upload error:', error);
      return { success: false, error: '上传失败' };
    }
  },

  getErrorMessage(code) {
    const messages = {
      timeout: '⏱️ 请求超时，请稍后重试\n\n建议：\n• 检查网络连接\n• 简化问题后重试',
      network: '❌ 无法连接到服务器，请检查后端服务是否运行',
      cancelled: '⏹️ 生成已停止'
    };
    return messages[code] || `❌ ${code.startsWith('server_') ? '服务器错误' : '发送失败'}`;
  }
};

// ===== Session Manager =====
const SageSessionManager = {
  createSession() {
    const sessions = SageState.get('sessions');
    const session = {
      id: SageUtils.generateId(),
      title: `新会话 ${sessions.length + 1}`,
      messages: [],
      enabledMcps: [],
      createTime: Date.now()
    };

    SageState.set('sessions', [session, ...sessions]);
    SageState.set('currentSessionId', session.id);
    this.save();
    return session;
  },

  async deleteSession(id) {
    // 先从后端删除
    const result = await SageAPI.deleteSession(id);

    if (!result.success) {
      return false;
    }

    // 更新本地状态
    const sessions = SageState.get('sessions').filter(s => s.id !== id);
    SageState.set('sessions', sessions);

    const currentId = SageState.get('currentSessionId');
    if (currentId === id) {
      SageState.set('currentSessionId', sessions[0]?.id || null);
    }
    this.save();
    return true;
  },

  clearAll() {
    SageState.set('sessions', []);
    SageState.set('currentSessionId', null);
    SageStorage.remove(SageStorage.KEYS.SESSIONS);
    this.createSession();
  },

  renameSession(id, title) {
    const sessions = SageState.get('sessions');
    const session = sessions.find(s => s.id === id);
    if (session) {
      session.title = title;
      SageState.set('sessions', [...sessions]);
      this.save();
    }
  },

  updateSessionTitle(id, firstMessage) {
    const sessions = SageState.get('sessions');
    const session = sessions.find(s => s.id === id);
    if (session && session.messages.length === 1) {
      const text = SageUtils.extractText(firstMessage);
      session.title = text.slice(0, 25) + (text.length > 25 ? '...' : '') || '[图片]';
      SageState.set('sessions', [...sessions]);
      this.save();
    }
  },

  addMessage(sessionId, message) {
    const sessions = SageState.get('sessions');
    const session = sessions.find(s => s.id === sessionId);
    if (session) {
      session.messages.push({
        id: SageUtils.generateId(),
        ...message,
        time: Date.now()
      });
      session.updateTime = Date.now();
      SageState.set('sessions', [...sessions]);
      this.save();
    }
  },

  deleteMessage(sessionId, messageId) {
    const sessions = SageState.get('sessions');
    const session = sessions.find(s => s.id === sessionId);
    if (session) {
      session.messages = session.messages.filter(m => m.id !== messageId);
      SageState.set('sessions', [...sessions]);
      this.save();
    }
  },

  save() {
    // 保存到本地存储（用于新创建的会话）
    const sessions = SageState.get('sessions');
    SageStorage.set(SageStorage.KEYS.SESSIONS, sessions);
  },

  async load() {
    // 从后端 API 加载会话列表
    const result = await SageAPI.getSessions();

    if (result.success && result.data) {
      const sessions = result.data.map(s => ({
        id: s.id,
        title: s.title,
        messages: [], // 消息按需加载
        createTime: Date.now(),
        latestTime: s.latest_time,
        messageCount: s.message_count || s.messageCount || 0
      }));

      SageState.set('sessions', sessions);
      if (sessions.length > 0) {
        const firstSessionId = sessions[0].id;
        // 先设置 currentSessionId，然后显式加载第一个会话的消息
        SageState.set('currentSessionId', firstSessionId);
        // 显式加载消息（避免订阅回调的异步时序问题）
        await this.loadSessionMessages(firstSessionId);
      }
    } else {
      // 如果 API 失败，尝试从本地存储加载
      const sessions = SageStorage.get(SageStorage.KEYS.SESSIONS) || [];
      SageState.set('sessions', sessions);
      if (sessions.length > 0) {
        SageState.set('currentSessionId', sessions[0].id);
      }
    }
  },

  async loadSessionMessages(sessionId) {
    // 按需加载会话消息
    const result = await SageAPI.getSessionMessages(sessionId);

    if (result.success && result.data) {
      const sessions = SageState.get('sessions');
      const session = sessions.find(s => s.id === sessionId);
      if (session) {
        session.messages = result.data.map((m, i) => ({
          id: m.id || `msg-${i}`,
          role: m.role,
          content: m.content,
          time: m.time ? new Date(m.time).getTime() : Date.now()
        }));
        SageState.set('sessions', [...sessions]);
      }
      return result.data;
    }
    return [];
  }
};

// ===== Export =====
window.SageCore = {
  State: SageState,
  Storage: SageStorage,
  Utils: SageUtils,
  API: SageAPI,
  SessionManager: SageSessionManager
};