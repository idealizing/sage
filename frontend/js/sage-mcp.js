/**
 * Sage - MCP API Module
 * MCP server management and session control
 */

const SageMCP = {
  baseURL: '/sage/api/v1',

  adminPassword: '',

  setPassword(pwd) {
    this.adminPassword = pwd;
    SageCore.Storage.set('sage_mcp_pwd', pwd);
  },

  clearPassword() {
    this.adminPassword = '';
    SageCore.Storage.remove('sage_mcp_pwd');
  },

  // 需要密码的请求头
  authHeaders() {
    return {
      'Content-Type': 'application/json',
      'X-Admin-Password': this.adminPassword
    };
  },

  // 无需密码的请求头
  baseHeaders() {
    return {
      'Content-Type': 'application/json'
    };
  },

  // 创建 MCP（需要密码）
  async create(config) {
    return axios.post(`${this.baseURL}/admin/mcp-servers`, config, {
      headers: this.authHeaders()
    });
  },

  // 获取列表（无需密码）
  async list() {
    return axios.get(`${this.baseURL}/admin/mcp-servers`, {
      headers: this.baseHeaders()
    });
  },

  // 删除 MCP（需要密码）
  async delete(id) {
    return axios.delete(`${this.baseURL}/admin/mcp-servers/${id}`, {
      headers: this.authHeaders()
    });
  },

  // 启动 MCP（无需密码）
  async start(id) {
    return axios.post(`${this.baseURL}/admin/mcp-servers/${id}/start`, {}, {
      headers: this.baseHeaders()
    });
  },

  // 停止 MCP（无需密码）
  async stop(id) {
    return axios.post(`${this.baseURL}/admin/mcp-servers/${id}/stop`, {}, {
      headers: this.baseHeaders()
    });
  },

  // 重启 MCP（无需密码）
  async restart(id) {
    return axios.post(`${this.baseURL}/admin/mcp-servers/${id}/restart`, {}, {
      headers: this.baseHeaders()
    });
  },

  async getSessionMcps(sessionId) {
    return axios.get(`${this.baseURL}/sessions/${sessionId}/mcps`);
  },

  async setSessionMcps(sessionId, mcpIds) {
    return axios.put(`${this.baseURL}/sessions/${sessionId}/mcps`, {
      mcp_ids: mcpIds
    });
  }
};

window.SageMCP = SageMCP;
window.MCP_API = SageMCP;
