# Self-Hosted Fonts

这三个字体由 `src/shared/styles/main.scss` 的 `@font-face` 引用。

**为什么 self-host**:`frontend/vite.config.ts` 配 `base: '/sage/'`,应用部署到生产
(`/var/www/sage`)时,Google Fonts / Fontshare CDN 可能被防火墙拦。
Self-host 保证离线 / 防火墙 / 任意部署方式都能拿到字体,不会让用户看
到系统字体回退 5 秒后字体回弹。

## 字体清单

| Family | 来源 | 用途 |
|---|---|---|
| General Sans | https://www.fontshare.com/fonts/general-sans | Body, UI |
| Fraunces | https://fonts.google.com/specimen/Fraunces | Display headings, page titles |
| Commit Mono | https://github.com/eigilnikolajsen/commit-mono | Code blocks, numbers, marginalia § |

## 文件放置(实际文件名,跟 `@font-face` 一一对应)

```
frontend/public/fonts/
├── general-sans/
│   ├── GeneralSans-400-Regular.woff2
│   ├── GeneralSans-500-Medium.woff2
│   ├── GeneralSans-600-Semibold.woff2
│   └── GeneralSans-700-Bold.woff2
├── fraunces/
│   └── Fraunces-Latin.woff2            (含 weight 100-900 + opsz 9-144 axes)
└── commit-mono/
    ├── CommitMono-400-Regular.ttf
    └── CommitMono-700-Regular.ttf
```

## 源 & 下载方式

`scripts/check-fonts.mjs` 会校验这些文件存在。重建方法:

### General Sans(Fontshare)

```bash
# Fontshare v2 CSS API 不返回 variable 文件,只按 weight 拆。
# 探 CSS,grep 出 woff2 URL,然后 curl。
for w in 400 500 600 700; do
  url=$(curl -sL -A "Mozilla/5.0" \
    "https://api.fontshare.com/v2/css?f[]=general-sans@${w}&display=swap" \
    | grep -oE 'https://cdn\.fontshare\.com/[^)]+\.woff2' | head -1)
  curl -sL "$url" -o "frontend/public/fonts/general-sans/GeneralSans-${w}-*.woff2"
done
```

或者直接打开 https://www.fontshare.com/fonts/general-sans 点 Download 拿 zip,
解压后挑 4 个 weight 放进 `general-sans/`,按上面的命名重命名。

### Fraunces(Google Fonts)

```bash
# Google Fonts CSS API 用 unicode-range 切 subset,latin subset 是单文件
# (内部含 variable axes)。要拿 latin 那个 woff2:
curl -sL -A "Mozilla/5.0" \
  'https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,400;9..144,700&display=swap' \
  | grep -A1 'latin' | grep -oE 'https://[^)]+\.woff2' | head -1
# 下载到 frontend/public/fonts/fraunces/Fraunces-Latin.woff2
```

**取舍**:Google Fonts CSS API 暴露 `opsz` axis 但不暴露 `SOFT/WONK` 风格轴
(Fontshare 才有)。plan §1.0 提到的 "Fraunces variable opsz + SOFT + WONK"
中的 SOFT/WONK 在 Google Fonts 路径上拿不到。Signature 设计语言
(marginalia 排版 / hairline 节奏 / filament scan)不依赖这两个轴,放弃
不影响视觉。

如果坚持要 SOFT/WONK,改走 https://github.com/undercasetype/Fraunces
下载 release zip,里面的 `Fraunces[SOFT,WONK,opsz,wght].ttf` 是 variable
源文件。**但需要 fonttools 转 woff2,本仓库不依赖这个工具。**

### Commit Mono(GitHub release)

```bash
curl -sL 'https://github.com/eigilnikolajsen/commit-mono/releases/latest' \
  | grep -oE 'https://github.com/[^"]+\.zip' | head -1
# 拿到 zip URL 后下载、解压,挑 CommitMono-400-Regular.ttf + 700 放进 commit-mono/
```

Fontshare v2 CSS API **不收录** Commit Mono(不在 top 100 fonts 列表里),
只能走 GitHub release。Release 只发 ttf,没 woff2,体积大一些(每 weight ~380KB),
但 Commit Mono 只在 code 块 / marginalia / 数字这三处出现,流量不大。

## 字体缺失时的行为

- `main.scss` 里所有 `@font-face` 都用 `font-display: swap` —— 浏览器先用
  fallback 栈渲染,字体下载好后无闪烁切换。
- 缺失时 fallback 链:General Sans → PingFang SC → HarmonyOS Sans SC →
  `-apple-system` → 系统 sans;Fraunces → Source Han Serif SC → Georgia;
  Commit Mono → JetBrains Mono → `ui-monospace`。
- 不影响构建,不影响 typecheck,不影响生产路由。`scripts/check-fonts.mjs`
  会在 `npm run check:fonts` 时 fail,提醒 CI/dev。

## 部署注意

- 字体放在 `public/`,Vite 不编译,直接以 `/sage/fonts/...` 路径提供(根据
  `vite.config.ts` 的 `base: '/sage/'`)。
- 部署到 nginx 时只需 `location /sage/fonts/` 静态服务即可,无 CORS 头
  需要(同源)。
- Subresource Integrity / preload / 字体子集化 等优化放到后续优化 PR,
  不在本次重构范围。
