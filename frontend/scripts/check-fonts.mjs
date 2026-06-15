#!/usr/bin/env node
/**
 * check-fonts.mjs — 校验 main.scss 期望的字体文件全部就位
 *
 * 用法:
 *   node scripts/check-fonts.mjs        # 默认检查,缺则 exit 1
 *   node scripts/check-fonts.mjs --warn # 缺则警告但 exit 0(给 dev 用)
 *
 * 在 main.scss 的 @font-face 里硬编码的文件名列表 —— 跟 main.scss 注释里
 * 列出的"实际文件结构"保持一致。改 main.scss 也要改这里(两份手动同步)。
 * 没解析 SCSS 的原因是脚本要在 node-only 跑,不带 sass 解析器。
 *
 * 字体放置指南:frontend/public/fonts/README.md
 */

import { existsSync, statSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, resolve } from 'node:path'

const __dirname = dirname(fileURLToPath(import.meta.url))
// scripts/ → frontend/
const FRONTEND_DIR = resolve(__dirname, '..')
const FONTS_DIR = resolve(FRONTEND_DIR, 'public', 'fonts')

/**
 * 期望的字体文件清单(跟 main.scss 的 @font-face 一一对应)
 *
 * 最小可接受 size(woff2 ≥ 5KB, ttf ≥ 100KB)
 * — 小于这个很可能是 HTML 错误页或下载失败产物
 */
const EXPECTED = [
  // General Sans — Fontshare, weight-specific woff2
  { file: 'general-sans/GeneralSans-400-Regular.woff2', minBytes: 5_000, source: 'Fontshare' },
  { file: 'general-sans/GeneralSans-500-Medium.woff2', minBytes: 5_000, source: 'Fontshare' },
  { file: 'general-sans/GeneralSans-600-Semibold.woff2', minBytes: 5_000, source: 'Fontshare' },
  { file: 'general-sans/GeneralSans-700-Bold.woff2', minBytes: 5_000, source: 'Fontshare' },

  // Fraunces — Google Fonts, latin variable woff2
  { file: 'fraunces/Fraunces-Latin.woff2', minBytes: 20_000, source: 'Google Fonts' },

  // Commit Mono — GitHub release, ttf only(无 woff2)
  { file: 'commit-mono/CommitMono-400-Regular.ttf', minBytes: 100_000, source: 'GitHub release' },
  { file: 'commit-mono/CommitMono-700-Regular.ttf', minBytes: 100_000, source: 'GitHub release' },
]

const warnMode = process.argv.includes('--warn')

let problems = 0
let totalBytes = 0

console.log(`Sage font check — 扫描 ${FONTS_DIR}`)
console.log('')

for (const { file, minBytes, source } of EXPECTED) {
  const fullPath = resolve(FONTS_DIR, file)
  if (!existsSync(fullPath)) {
    console.error(`  ✗ MISSING  ${file}  (源:${source})`)
    problems++
    continue
  }
  const { size } = statSync(fullPath)
  totalBytes += size
  if (size < minBytes) {
    console.error(
      `  ✗ TOO SMALL  ${file}  (${size} bytes, 期望 ≥${minBytes} — 可能是 HTML 错误页)`
    )
    problems++
    continue
  }
  const sizeKB = (size / 1024).toFixed(1)
  console.log(`  ✓ ${file.padEnd(46)} ${sizeKB.padStart(7)} KB`)
}

console.log('')
console.log(`  共 ${EXPECTED.length} 个文件,累计 ${(totalBytes / 1024).toFixed(1)} KB`)

if (problems > 0) {
  console.error('')
  console.error(`  ✗ ${problems} 个问题。`)
  console.error('')
  console.error('  重建方法见 frontend/public/fonts/README.md。')
  console.error('  字体缺失不阻塞 dev / build(font-display: swap + fallback 链),')
  console.error('  但生产环境的视觉会回到系统字体。')
  console.error('')
  process.exit(warnMode ? 0 : 1)
}

console.log('')
console.log('  ✓ 全部就位。')
console.log('')
