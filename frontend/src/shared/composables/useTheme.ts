import { ref, watch } from 'vue'

type Theme = 'light' | 'dark'

const current = ref<Theme>((localStorage.getItem('sage_theme') as Theme) || 'dark')

function apply(theme: Theme) {
  document.documentElement.setAttribute('data-theme', theme)
  localStorage.setItem('sage_theme', theme)

  const hljsTheme = document.getElementById('hljs-theme') as HTMLLinkElement | null
  if (hljsTheme) {
    hljsTheme.href = theme === 'dark'
      ? 'https://cdn.jsdelivr.net/npm/highlight.js@11.9.0/styles/tokyo-night-dark.min.css'
      : 'https://cdn.jsdelivr.net/npm/highlight.js@11.9.0/styles/github.min.css'
  }
}

watch(current, apply, { immediate: true })

export function useTheme() {
  function toggle() {
    current.value = current.value === 'dark' ? 'light' : 'dark'
  }

  function set(theme: Theme) {
    current.value = theme
  }

  return { current, toggle, set }
}