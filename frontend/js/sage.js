/**
 * Sage - Main Entry Point
 * Initialize the application
 */

document.addEventListener('DOMContentLoaded', async () => {
  // Initialize Theme
  SageUI.Theme.init();

  // Initialize Markdown
  SageUI.Markdown.init();

  // Initialize components
  SageUI.Sidebar.init();
  SageUI.Chat.init();
  SageUI.Settings.init();
  SageUI.MemoryViz.init();

  // Load sessions from backend API (including messages for the first session)
  await SageCore.SessionManager.load();

  // Create initial session if none exists
  if (SageCore.State.get('sessions').length === 0) {
    SageCore.SessionManager.createSession();
  }

  // 手动触发渲染，确保消息显示
  SageUI.Chat.render();

  // Mark app as ready
  SageCore.State.set('appReady', true);

  console.log('🧙‍♂️ Sage initialized successfully');
});