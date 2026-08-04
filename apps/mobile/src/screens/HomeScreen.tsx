/** HomeScreen — project list + quick actions + Jarword branding. */

import React, { useEffect, useState } from 'react'
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native'
import type { NativeStackScreenProps } from '@react-navigation/native-stack'

import { useTheme } from '../components/ThemeContext'
import { api } from '../api/client'
import type { Project } from '../types'
import type { RootStackParamList } from '../App'

type Props = NativeStackScreenProps<RootStackParamList, 'Home'>

/** Mock projects used when the server is unreachable (stub mode). */
const MOCK_PROJECTS: Project[] = [
  {
    id: 'demo-1',
    name: 'RLC Paper Analysis',
    path: '~/Projects/rlc-paper',
    created_at: '2025-01-12T10:00:00Z',
  },
  {
    id: 'demo-2',
    name: 'Jarword Design Notes',
    path: '~/Projects/jarvis-word',
    created_at: '2025-02-03T14:30:00Z',
  },
]

export function HomeScreen({ navigation }: Props) {
  const { colors } = useTheme()
  const [projects, setProjects] = useState<Project[]>(MOCK_PROJECTS)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    let active = true
    setLoading(true)
    api.listProjects()
      .then((list) => { if (active && list.length) setProjects(list) })
      .catch(() => { /* fall back to mock data */ })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [])

  const quickActions = [
    { label: 'New Document', target: 'DocumentView' as const, icon: 'doc' },
    { label: 'Open Graph', target: 'GraphView' as const, icon: 'graph' },
    { label: 'Settings', target: 'Settings' as const, icon: 'gear' },
  ]

  return (
    <ScrollView
      style={[styles.container, { backgroundColor: colors.background }]}
      contentContainerStyle={styles.content}
      testID="home-screen"
    >
      {/* Logo / title */}
      <View style={styles.brandRow}>
        <View style={[styles.logoMark, { backgroundColor: colors.primary }]}>
          <Text style={styles.logoMarkText}>W</Text>
        </View>
        <View>
          <Text style={[styles.title, { color: colors.text }]}>Jarword</Text>
          <Text style={[styles.subtitle, { color: colors.textSecondary }]}>
            cognitive computing, local-first
          </Text>
        </View>
      </View>

      {/* Quick actions */}
      <View style={styles.section}>
        <Text style={[styles.sectionTitle, { color: colors.textSecondary }]}>
          QUICK ACTIONS
        </Text>
        <View style={styles.actionRow}>
          {quickActions.map((action) => (
            <Pressable
              key={action.label}
              onPress={() => navigation.navigate(action.target)}
              style={({ pressed }) => [
                styles.actionBtn,
                { backgroundColor: colors.surface, borderColor: colors.surfaceBorder },
                pressed && styles.pressed,
              ]}
            >
              <Text style={styles.actionIcon}>
                {action.icon === 'doc' ? '📄' : action.icon === 'graph' ? '🕸' : '⚙'}
              </Text>
              <Text style={[styles.actionLabel, { color: colors.text }]}>
                {action.label}
              </Text>
            </Pressable>
          ))}
        </View>
      </View>

      {/* Projects */}
      <View style={styles.section}>
        <Text style={[styles.sectionTitle, { color: colors.textSecondary }]}>
          PROJECTS {loading ? '· loading' : ''}
        </Text>
        {projects.map((project) => (
          <Pressable
            key={project.id}
            onPress={() => navigation.navigate('GraphView', { projectId: project.id })}
            style={({ pressed }) => [
              styles.projectRow,
              { backgroundColor: colors.surface, borderColor: colors.surfaceBorder },
              pressed && styles.pressed,
            ]}
          >
            <View style={{ flex: 1 }}>
              <Text style={[styles.projectName, { color: colors.text }]}>
                {project.name}
              </Text>
              <Text
                style={[styles.projectPath, { color: colors.textSecondary }]}
                numberOfLines={1}
              >
                {project.path}
              </Text>
            </View>
            <Text style={[styles.chevron, { color: colors.textSecondary }]}>›</Text>
          </Pressable>
        ))}
      </View>
    </ScrollView>
  )
}

const styles = StyleSheet.create({
  container: { flex: 1 },
  content: { padding: 16, paddingBottom: 40 },
  brandRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 14,
    marginBottom: 24,
  },
  logoMark: {
    width: 48,
    height: 48,
    borderRadius: 12,
    alignItems: 'center',
    justifyContent: 'center',
  },
  logoMarkText: {
    color: '#fff',
    fontSize: 26,
    fontWeight: '700',
  },
  title: { fontSize: 24, fontWeight: '700' },
  subtitle: { fontSize: 13, marginTop: 2 },
  section: { marginBottom: 24 },
  sectionTitle: {
    fontSize: 11,
    fontWeight: '600',
    letterSpacing: 1,
    marginBottom: 10,
  },
  actionRow: {
    flexDirection: 'row',
    gap: 10,
  },
  actionBtn: {
    flex: 1,
    borderRadius: 12,
    borderWidth: 1,
    paddingVertical: 16,
    alignItems: 'center',
    gap: 6,
  },
  actionIcon: { fontSize: 22 },
  actionLabel: { fontSize: 12, fontWeight: '600' },
  projectRow: {
    flexDirection: 'row',
    alignItems: 'center',
    borderWidth: 1,
    borderRadius: 12,
    padding: 14,
    marginVertical: 4,
  },
  projectName: { fontSize: 15, fontWeight: '600' },
  projectPath: { fontSize: 12, marginTop: 2 },
  chevron: { fontSize: 22, fontWeight: '300' },
  pressed: { opacity: 0.7 },
})
