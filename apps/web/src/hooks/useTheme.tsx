/** useTheme — three-mode theme support (Light, Dark, System).
 *
 * The theme is persisted to localStorage under `jarword-theme`. When the
 * user selects "system", the resolved theme follows the OS preference via
 * `prefers-color-scheme` and updates live when the OS setting changes.
 *
 * The actual applied theme is written to the `data-theme` attribute on the
 * `<html>` element. `resolvedTheme` is always either `'light'` or `'dark'`
 * (never `'system'`) so consumers can branch on the concrete appearance.
 */

import {
  createContext,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'

export type Theme = 'light' | 'dark' | 'system'
export type ResolvedTheme = 'light' | 'dark'

export interface ThemeContext {
  /** The user's selected theme preference. */
  theme: Theme
  /** The concrete theme currently applied (never 'system'). */
  resolvedTheme: ResolvedTheme
  /** Set the theme preference explicitly. */
  setTheme: (theme: Theme) => void
  /** Cycle through light → system → dark → light. */
  toggleTheme: () => void
}

const STORAGE_KEY = 'jarword-theme'
const MEDIA_QUERY = '(prefers-color-scheme: dark)'

const ThemeContextValue = createContext<ThemeContext | null>(null)

/** Read the persisted theme preference, defaulting to 'system'. */
function readStoredTheme(): Theme {
  if (typeof window === 'undefined') return 'system'
  const stored = localStorage.getItem(STORAGE_KEY)
  if (stored === 'light' || stored === 'dark' || stored === 'system') {
    return stored
  }
  return 'system'
}

/** Resolve a theme preference to a concrete light/dark value. */
function resolveTheme(theme: Theme): ResolvedTheme {
  if (theme === 'system') {
    if (typeof window === 'undefined' || !window.matchMedia) return 'light'
    return window.matchMedia(MEDIA_QUERY).matches ? 'dark' : 'light'
  }
  return theme
}

/** Apply the resolved theme to the document root. */
function applyTheme(resolved: ResolvedTheme): void {
  if (typeof document === 'undefined') return
  document.documentElement.setAttribute('data-theme', resolved)
}

interface ThemeProviderProps {
  children: ReactNode
  /** Override the initial theme (mainly for testing). */
  initialTheme?: Theme
}

/** Provider that owns theme state and syncs it to the DOM + localStorage. */
export function ThemeProvider({ children, initialTheme }: ThemeProviderProps) {
  const [theme, setThemeState] = useState<Theme>(
    () => initialTheme ?? readStoredTheme()
  )
  const [resolvedTheme, setResolvedTheme] = useState<ResolvedTheme>(() =>
    resolveTheme(initialTheme ?? readStoredTheme())
  )

  // Apply + persist whenever the preference changes.
  useEffect(() => {
    const resolved = resolveTheme(theme)
    setResolvedTheme(resolved)
    applyTheme(resolved)
    localStorage.setItem(STORAGE_KEY, theme)
  }, [theme])

  // When in system mode, follow live OS preference changes.
  useEffect(() => {
    if (theme !== 'system' || typeof window === 'undefined' || !window.matchMedia) {
      return
    }
    const mql = window.matchMedia(MEDIA_QUERY)
    const handler = (e: MediaQueryListEvent) => {
      const resolved: ResolvedTheme = e.matches ? 'dark' : 'light'
      setResolvedTheme(resolved)
      applyTheme(resolved)
    }
    mql.addEventListener('change', handler)
    return () => mql.removeEventListener('change', handler)
  }, [theme])

  const value = useMemo<ThemeContext>(
    () => ({
      theme,
      resolvedTheme,
      setTheme: (next: Theme) => setThemeState(next),
      toggleTheme: () => {
        setThemeState((prev) => {
          if (prev === 'light') return 'system'
          if (prev === 'system') return 'dark'
          return 'light'
        })
      },
    }),
    [theme, resolvedTheme]
  )

  return <ThemeContextValue.Provider value={value}>{children}</ThemeContextValue.Provider>
}

/** Access the current theme context. Throws if used outside a ThemeProvider. */
export function useTheme(): ThemeContext {
  const ctx = useContext(ThemeContextValue)
  if (!ctx) {
    throw new Error('useTheme must be used within a ThemeProvider')
  }
  return ctx
}
