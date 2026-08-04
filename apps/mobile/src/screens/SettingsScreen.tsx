/** SettingsScreen — theme toggle, user level selector, about. */

import React, { useState } from 'react'
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native'
import type { NativeStackScreenProps } from '@react-navigation/native-stack'

import { useTheme, type ThemeMode } from '../components/ThemeContext'
import type { UserLevel } from '../types'
import type { RootStackParamList } from '../App'

type Props = NativeStackScreenProps<RootStackParamList, 'Settings'>

const THEME_OPTIONS: { mode: ThemeMode; label: string }[] = [
  { mode: 'light', label: 'Light' },
  { mode: 'dark', label: 'Dark' },
  { mode: 'system', label: 'System' },
]

const LEVEL_OPTIONS: { level: UserLevel; label: string; hint: string }[] = [
  { level: 'beginner', label: 'Beginner', hint: 'More guidance, simpler views' },
  { level: 'intermediate', label: 'Intermediate', hint: 'Balanced detail' },
  { level: 'advanced', label: 'Advanced', hint: 'Full detail, power features' },
]

export function SettingsScreen(_: Props) {
  const { colors, mode, setMode } = useTheme()
  const [level, setLevel] = useState<UserLevel>('intermediate')

  return (
    <ScrollView
      style={[styles.container, { backgroundColor: colors.background }]}
      contentContainerStyle={styles.content}
      testID="settings-screen"
    >
      {/* Theme */}
      <View style={styles.section}>
        <Text style={[styles.sectionTitle, { color: colors.textSecondary }]}>
          APPEARANCE
        </Text>
        <View style={styles.segmentedRow}>
          {THEME_OPTIONS.map((opt) => {
            const active = mode === opt.mode
            return (
              <Pressable
                key={opt.mode}
                onPress={() => setMode(opt.mode)}
                style={[
                  styles.segment,
                  {
                    backgroundColor: active ? colors.primary : colors.surface,
                    borderColor: active ? colors.primary : colors.surfaceBorder,
                  },
                ]}
              >
                <Text
                  style={{
                    color: active ? colors.primaryText : colors.text,
                    fontSize: 13,
                    fontWeight: '600',
                  }}
                >
                  {opt.label}
                </Text>
              </Pressable>
            )
          })}
        </View>
      </View>

      {/* User level */}
      <View style={styles.section}>
        <Text style={[styles.sectionTitle, { color: colors.textSecondary }]}>
          USER LEVEL
        </Text>
        {LEVEL_OPTIONS.map((opt) => {
          const active = level === opt.level
          return (
            <Pressable
              key={opt.level}
              onPress={() => setLevel(opt.level)}
              style={({ pressed }) => [
                styles.levelRow,
                { backgroundColor: colors.surface, borderColor: colors.surfaceBorder },
                active && { borderColor: colors.primary, borderWidth: 2 },
                pressed && styles.pressed,
              ]}
            >
              <View style={{ flex: 1 }}>
                <Text style={[styles.levelLabel, { color: colors.text }]}>
                  {opt.label}
                </Text>
                <Text style={[styles.levelHint, { color: colors.textSecondary }]}>
                  {opt.hint}
                </Text>
              </View>
              <View
                style={[
                  styles.radio,
                  { borderColor: active ? colors.primary : colors.surfaceBorder },
                ]}
              >
                {active && <View style={[styles.radioFill, { backgroundColor: colors.primary }]} />}
              </View>
            </Pressable>
          )
        })}
      </View>

      {/* About */}
      <View style={styles.section}>
        <Text style={[styles.sectionTitle, { color: colors.textSecondary }]}>
          ABOUT
        </Text>
        <View style={[styles.aboutCard, { backgroundColor: colors.surface, borderColor: colors.surfaceBorder }]}>
          <Text style={[styles.aboutTitle, { color: colors.text }]}>Jarword Mobile</Text>
          <Text style={[styles.aboutText, { color: colors.textSecondary }]}>
            Version 0.1.0 (stub)
          </Text>
          <Text style={[styles.aboutText, { color: colors.textSecondary }]}>
            A local-first cognitive computing environment. The mobile app is a
            companion viewer for CogGraphs and documents produced by the
            Jarword server.
          </Text>
          <Text style={[styles.aboutText, { color: colors.textSecondary }]}>
            Provenance is non-negotiable: every node and edge traces to a
            source span.
          </Text>
        </View>
      </View>
    </ScrollView>
  )
}

const styles = StyleSheet.create({
  container: { flex: 1 },
  content: { padding: 16, paddingBottom: 40 },
  section: { marginBottom: 28 },
  sectionTitle: {
    fontSize: 11,
    fontWeight: '600',
    letterSpacing: 1,
    marginBottom: 12,
  },
  segmentedRow: { flexDirection: 'row', gap: 8 },
  segment: {
    flex: 1,
    borderWidth: 1,
    borderRadius: 10,
    paddingVertical: 12,
    alignItems: 'center',
  },
  levelRow: {
    flexDirection: 'row',
    alignItems: 'center',
    borderWidth: 1,
    borderRadius: 12,
    padding: 14,
    marginVertical: 4,
  },
  levelLabel: { fontSize: 15, fontWeight: '600' },
  levelHint: { fontSize: 12, marginTop: 2 },
  radio: {
    width: 22,
    height: 22,
    borderRadius: 11,
    borderWidth: 2,
    alignItems: 'center',
    justifyContent: 'center',
  },
  radioFill: { width: 10, height: 10, borderRadius: 5 },
  aboutCard: {
    borderWidth: 1,
    borderRadius: 12,
    padding: 16,
    gap: 8,
  },
  aboutTitle: { fontSize: 17, fontWeight: '700' },
  aboutText: { fontSize: 13, lineHeight: 19 },
  pressed: { opacity: 0.7 },
})
