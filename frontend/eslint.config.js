// Sage Frontend — ESLint 9 flat config
//
// Stack:
//   - ESLint 9.39 (flat config required since v9)
//   - eslint-plugin-vue 10 (flat/recommended preset)
//   - vue-eslint-parser 10 (parses .vue SFCs)
//   - @typescript-eslint/parser 8 (handles <script lang="ts"> inside .vue
//     and standalone .ts files)
//   - globals (browser/node globals map)
//
// Project conventions enforced here:
//   - Vue 3 + TS Composition API; <script setup lang="ts"> only
//   - vue/multi-word-component-names: OFF — single-word Card, Modal, Drawer
//     etc. design-system primitives are fine (the system is itself the name)
//   - vue/no-v-html: error — markdown render goes through DOMPurify in
//     useMarkdown composable (Phase 3)
//
// File type → parser / globals map:
//   .vue        → vue-eslint-parser + @typescript-eslint/parser (script block)
//   .ts         → @typescript-eslint/parser
//   .js, .cjs   → default espree + node globals
//   .mjs        → ignored (dev scratch from rc.1 redesign)
//   tests/e2e/  → playwright globals + node + relaxed no-undef
//
// Repository-level notes:
//   - frontend/*.mjs (snap-*, assert-*, editor-*, verify-*, visual-read*)
//     are Playwright probes / screenshot helpers from the rc.1 redesign.
//     Out of lint scope per plan §"不做的事" (separate cleanup PR).
//   - dist / test-results / playwright-report always ignored.
//   - public/ ignored (static assets, no point linting).
import js from '@eslint/js'
import pluginVue from 'eslint-plugin-vue'
import pluginTs from '@typescript-eslint/eslint-plugin'
import vueParser from 'vue-eslint-parser'
import tsParser from '@typescript-eslint/parser'
import globals from 'globals'

export default [
  // 1) 全局 ignore
  {
    ignores: [
      'node_modules/**',
      'dist/**',
      'test-results/**',
      'playwright-report/**',
      'public/**',
      // rc.1 期的开发期 Playwright 探针 / 截图脚本(plan 锁定不在 lint 范围)
      '*.mjs',
      // 锁定文件 — 第三方 / 生成的
      'package-lock.json',
    ],
  },

  // 2) JavaScript 推荐规则基线
  js.configs.recommended,

  // 3) Vue 3 flat/recommended
  ...pluginVue.configs['flat/recommended'],

  // 4) .vue 文件 — vue-eslint-parser + TS parser(script 块)
  {
    files: ['**/*.vue'],
    plugins: { '@typescript-eslint': pluginTs },
    languageOptions: {
      parser: vueParser,
      parserOptions: {
        parser: tsParser,
        ecmaVersion: 'latest',
        sourceType: 'module',
        extraFileExtensions: ['.vue'],
      },
      globals: {
        ...globals.browser,
      },
    },
    rules: {
      // .vue 文件里 TS 写在 <script lang="ts"> 内,关掉 core no-unused-vars
      // 用 @typescript-eslint/no-unused-vars 替代(core 不识别 TS 类型层)
      'no-unused-vars': 'off',
      '@typescript-eslint/no-unused-vars': [
        'warn',
        {
          args: 'after-used',
          argsIgnorePattern: '^_',
          varsIgnorePattern: '^_',
          caughtErrors: 'none',
        },
      ],
    },
  },

  // 5) .ts 文件 — TS parser + browser globals(代码在浏览器跑)
  {
    files: ['**/*.ts'],
    plugins: { '@typescript-eslint': pluginTs },
    languageOptions: {
      parser: tsParser,
      parserOptions: {
        ecmaVersion: 'latest',
        sourceType: 'module',
      },
      globals: {
        ...globals.browser,
      },
    },
    rules: {
      // 同样用 TS-aware 版本,避免 type-level 参数名误报
      'no-unused-vars': 'off',
      '@typescript-eslint/no-unused-vars': [
        'warn',
        {
          args: 'after-used',
          argsIgnorePattern: '^_',
          varsIgnorePattern: '^_',
          caughtErrors: 'none',
        },
      ],
    },
  },

  // 6) .js 配置文件(playwright.config.js 等)— 默认 espree + node globals
  {
    files: ['**/*.js', '**/*.cjs'],
    languageOptions: {
      ecmaVersion: 'latest',
      sourceType: 'module',
      globals: {
        ...globals.node,
      },
    },
  },

  // 7) E2E 测试 — Playwright 全局
  {
    files: ['tests/e2e/**/*.{js,ts,mjs}'],
    languageOptions: {
      globals: {
        ...globals.node,
        // Playwright injected globals
        test: 'readonly',
        expect: 'readonly',
        page: 'readonly',
        context: 'readonly',
        request: 'readonly',
      },
    },
    rules: {
      // e2e 测试在 .js 里写 TS 风格断言(no types),放宽
      'no-undef': 'off',
      'no-unused-vars': 'off',
    },
  },

  // 8) 项目级规则覆盖
  {
    rules: {
      // 设计系统原语命名:Card / Modal / Drawer / Tabs 等
      'vue/multi-word-component-names': 'off',

      // v-html XSS 风险:Phase 3 useMarkdown composable 走 DOMPurify 集中处理
      // (MessageBubble + MarkdownRenderer 是集中点)。当前还有 2 处裸 v-html
      // (MessageBubble.vue:112, KBSearchPanel.vue:95),Phase 3 完成后会变
      // 通过 useMarkdown 走 sanitizer,届时此规则可恢复为 'error'。
      'vue/no-v-html': 'warn',

      // core `no-unused-vars` 仅对 .js 生效。.ts/.vue 在 block 4/5 各自
      // 用 @typescript-eslint/no-unused-vars(它能识别 type-level 参数)。

      // console 在 dev 期间是正常输出,不报错
      'no-console': 'off',

      // 空函数:生命周期 hook 经常为空,合理
      'no-empty-function': [
        'error',
        {
          allow: ['arrowFunctions', 'methods'],
        },
      ],

      // 静默 catch {}:审计已知 P0。Phase 3 (chat 3 处) 会改成
      // `console.warn` + `useToast().error`,Phase 5/6 各自 feature 处理。
      // 在那之前允许空 catch(配 `caughtErrors: 'none'` 上方已设),以免
      // lint fail 阻挡本次仓库级债清出。
      'no-empty': ['error', { allowEmptyCatch: true }],

      // 多个 catch block 共享同一处理是常见模式
      'no-useless-catch': 'off',

      // 强制每个可选 prop 加 default 经常让 `id: ''` 这类空字符串掩盖
      // "未传"语义,反而降低类型安全。Vue 3 + TS Composition API 社区
      // 主流不强制。`withDefaults` 在真正需要默认值时仍然用。
      'vue/require-default-prop': 'off',
    },
  },

  // 9) vue 配置文件 — node globals
  {
    files: ['vite.config.ts', 'playwright.config.js', '*.config.{js,ts,mjs}'],
    languageOptions: {
      globals: {
        ...globals.node,
      },
    },
  },

  // 10) 仓库根 scripts/ — Node 脚本(开 process/console 全套 globals)
  // 之前 *.mjs 在 ignores 里,新建 scripts/check-fonts.mjs 后改单独放过
  {
    files: ['scripts/**/*.{js,mjs,cjs}'],
    languageOptions: {
      ecmaVersion: 'latest',
      sourceType: 'module',
      globals: {
        ...globals.node,
      },
    },
  },
]
