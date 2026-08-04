/** Theme provider — dark/light mode with AsyncStorage persistence (mocked).
 *
 * In a real app this would use @react-native-async-storage/async-storage.
 * For the stub we keep an in-memory fallback so the code compiles and tests
 * run without native modules.
 */

import React, {
  createContext,
  useContext,
  useEffect,
  useMemo,
  useState,
} from 'react'
import { useColorScheme } from 'react-native'

export type ThemeMode = 'light' | 'dark' | 'system'

export interface ThemeColors {
  background: string
  surface: string
  surfaceBorder: string
  text: string
  textSecondary: string
  primary: string
  primaryText: string
  danger: string
  kindColors: Record<string, string>
}

export const lightColors: ThemeColors = {
  background: '#f7f7f8',
  surface: '#ffffff',
  surfaceBorder: '#e5e5e7',
  text: '#1a1a1a',
  textSecondary: '#6b6b70',
  primary: '#2563eb',
  primaryText: '#ffffff',
  danger: '#dc2626',
  kindColors: {
    concept: '#6366f1',
    claim: '#ec4899',
    entity: '#14b8a6',
    system: '#f59e0b',
    component: '#f97316',
    metric: '#0ea5e9',
    method: '#8b5cf6',
    tool: '#22c55e',
    risk: '#ef4444',
    decision: '#eab308',
    question: '#a855f7',
    evidence: '#10b981',
    assumption: '#f43f5e',
    tradeoff: '#06b6d4',
    topic: '#84cc16',
    other: '#9ca3af',
  },
}

export const darkColors: ThemeColors = {
  background: '#0a0a0a',
  surface: '#161618',
  surfaceBorder: '#2a2a2e',
  text: '#f4f4f5',
  textSecondary: '#a1a1aa',
  primary: '#3b82f6',
  primaryText: '#ffffff',
  danger: '#f87171',
  kindColors: {
    concept: '#818cf8',
    claim: '#f472b6',
    entity: '#2dd4bf',
    system: '#fbbf24',
    component: '#fb923c',
    metric: '#38bdf8',
    method: '#a78bfa',
    tool: '#4ade80',
    risk: '#f87171',
    decision: '#facc15',
    question: '#c084fc',
    evidence: '#34d399',
    assumption: '#fb7185',
    tradeoff: '#22d3ee',
    topic: '#a3e635',
    other: '#d1d5db',
  },
}

interface ThemeContextValue {
  mode: ThemeMode
  resolved: 'light' | 'dark'
  colors: ThemeColors
  setMode: (mode: ThemeMode) => void
  toggle: () => void
}

const ThemeContext = createContext<ThemeContextValue | undefined>(undefined)

/** Mock AsyncStorage — a module-level map. Real app swaps this for
 *  @react-native-async-storage/async-storage. */
const mockStore = new Map<string, string>()

const mockAsyncStorage = {
  async getItem(key: string): Promise<string | null> {
    return mockStore.get(key) ?? null
  },
  async setItem(key: string, value: string): Promise<void> {
    mockStore.set(key, value)
  },
}

const STORAGE_KEY = 'jarword.theme'

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  const systemScheme = useColorScheme()
  const [mode, setModeState] = useState<ThemeMode>('system')

  // Load persisted preference on mount.
  useEffect(() => {
    let active = true
    mockAsyncStorage.getItem(STORAGE_KEY).then((stored) => {
      if (active && stored === 'light' || stored === 'dark' || stored === 'system') {
        setModeState(stored)
      }
    })
    return () => { active = false }
  }, [])

  const setMode = (next: ThemeMode) => {
    setModeState(next)
    void mockAsyncStorage.setItem(STORAGE_KEY, next)
  }

  const resolved: 'light' | 'dark' =
    mode === 'system' ? (systemScheme === 'dark' ? 'dark' : 'light') : mode

  const colors = resolved === 'dark' ? darkColors : lightColors

  const value = useMemo<ThemeContextValue>(
    () => ({
      mode,
      resolved,
      colors,
      setMode,
      toggle: () => setMode(resolved === 'dark' ? 'light' : 'dark'),
    }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [mode, resolved, colors],
  )

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>
}

export function useTheme(): ThemeContextValue {
  const ctx = useContext(ThemeContext)
  if (!ctx) {
    throw new Error('useTheme must be used within a ThemeProvider')
  }
  return ctx
}
