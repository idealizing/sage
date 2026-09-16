import { marked } from 'marked'
import hljs from 'highlight.js/lib/core'
import bash from 'highlight.js/lib/languages/bash'
import css from 'highlight.js/lib/languages/css'
import javascript from 'highlight.js/lib/languages/javascript'
import json from 'highlight.js/lib/languages/json'
import markdown from 'highlight.js/lib/languages/markdown'
import python from 'highlight.js/lib/languages/python'
import sql from 'highlight.js/lib/languages/sql'
import typescript from 'highlight.js/lib/languages/typescript'
import xml from 'highlight.js/lib/languages/xml'
import DOMPurify from 'dompurify'

hljs.registerLanguage('bash', bash)
hljs.registerLanguage('css', css)
hljs.registerLanguage('javascript', javascript)
hljs.registerLanguage('json', json)
hljs.registerLanguage('markdown', markdown)
hljs.registerLanguage('python', python)
hljs.registerLanguage('sql', sql)
hljs.registerLanguage('typescript', typescript)
hljs.registerLanguage('xml', xml)

for (const [alias, language] of [
  ['sh', bash],
  ['shell', bash],
  ['js', javascript],
  ['md', markdown],
  ['py', python],
  ['ts', typescript],
  ['html', xml],
  ['vue', xml],
] as const) {
  hljs.registerLanguage(alias, language)
}

/**
 * useMarkdown — 模块级 marked + hljs + DOMPurify 渲染(单例,避免每条消息都重配 marked)。
 *
 * 用法:
 *   const { render } = useMarkdown()
 *   const html = render('# hello\n```ts\nconst x = 1\n```')
 */
let configured = false

function configure() {
  if (configured) return
  marked.setOptions({
    gfm: true,
    breaks: true,
  })
  configured = true
}

/**
 * marked v15 不再支持 `highlight` 配置项;改用 post-render 替换 <pre><code> 块。
 * hljs 11 的 highlight() 仍然在 API 中,直接调用。
 */
function highlightCodeBlocks(html: string): string {
  return html.replace(
    /<pre><code(?:\s+class="language-([^"]*)")?>([\s\S]*?)<\/code><\/pre>/g,
    (_match, lang: string | undefined, code: string) => {
      const decoded = decodeHtml(code)
      let highlighted: string
      try {
        if (lang && hljs.getLanguage(lang)) {
          highlighted = hljs.highlight(decoded, { language: lang, ignoreIllegals: true }).value
        } else {
          highlighted = code
        }
      } catch (error: unknown) {
        console.warn('Code highlighting failed; rendering escaped code.', error)
        highlighted = code
      }
      const langClass = lang ? ` class="language-${escapeHtml(lang)} hljs"` : ' class="hljs"'
      return `<pre><code${langClass}>${highlighted}</code></pre>`
    }
  )
}

function decodeHtml(s: string): string {
  return s
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'")
    .replace(/&amp;/g, '&')
}

function escapeHtml(s: string): string {
  return s
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

export function useMarkdown() {
  configure()
  return {
    /** 渲染 markdown → 净化后的 HTML */
    render(source: string): string {
      const raw = marked.parse(source, { async: false }) as string
      const withHighlight = highlightCodeBlocks(raw)
      return DOMPurify.sanitize(withHighlight, {
        ADD_ATTR: ['target', 'rel'],
        ALLOWED_TAGS: [
          'a', 'b', 'i', 'em', 'strong', 'code', 'pre', 'br', 'p', 'span',
          'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'ul', 'ol', 'li',
          'blockquote', 'img', 'table', 'thead', 'tbody', 'tr', 'th', 'td',
          'hr', 'del', 'kbd', 'mark', 'sub', 'sup',
        ],
      })
    },
    /**
     * 转义纯文本,query 命中部分包 `<mark>`,再走 DOMPurify 二次清洗。
     *
     * 用途:检索来源显示用户文档片段(原 content 是后端
     * 返回的 chunk,query 是用户输入)要 highlight,但不能 raw 拼 HTML。
     * useMarkdown.render() 不适用(那段不是 markdown),所以另开一个轻量 API。
     */
    highlightText(text: string, query: string): string {
      if (!text) return ''
      const escaped = escapeHtml(text)
      if (!query.trim()) return escaped
      const re = new RegExp(escapeRegex(query), 'gi')
      const marked = escaped.replace(re, m => `<mark>${m}</mark>`)
      return DOMPurify.sanitize(marked, {
        ALLOWED_TAGS: ['mark'],
        ALLOWED_ATTR: [],
      })
    },
    /** 直接转义 HTML,用于 attribute 注入 */
    escape: escapeHtml,
  }
}

function escapeRegex(s: string): string {
  return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}
