/** DocumentViewScreen — read-only markdown viewer with provenance highlights.
 *
 * Renders a very small subset of markdown (headings, paragraphs, bold) as
 * React Native Text. Spans with provenance are highlighted and tappable to
 * show the source snippet.
 */

import React, { useEffect, useState } from 'react'
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native'
import type { NativeStackScreenProps } from '@react-navigation/native-stack'

import { useTheme } from '../components/ThemeContext'
import { api } from '../api/client'
import type { Document, Provenance } from '../types'
import type { RootStackParamList } from '../App'

type Props = NativeStackScreenProps<RootStackParamList, 'DocumentView'>

/** Mock document used in stub mode. */
const MOCK_DOC: Document = {
  id: 'doc-mock',
  project_id: 'demo-1',
  filename: 'system-dynamics.md',
  format: 'markdown',
  content: [
    '# System Dynamics',
    '',
    'A **reinforcing loop** amplifies change in one direction, while a',
    '**balancing loop** seeks equilibrium. Delays in feedback loops tend',
    'to produce oscillation.',
    '',
    '## Stocks and Flows',
    '',
    'A stock accumulates over time; a flow is the rate of change of a',
    'stock. The stock-and-flow model is the formal core of system dynamics.',
  ].join('\n'),
  chunks: [],
  created_at: '2025-01-12T10:00:00Z',
  lossy: false,
}

/** Mock provenance spans — ranges [start, end) into the content string. */
const MOCK_PROVENANCE: (Provenance & { start: number; end: number })[] = [
  {
    document_id: 'doc-mock',
    chunk_id: 'c1',
    char_start: 3,
    char_end: 19,
    snippet: 'System Dynamics',
    start: 3,
    end: 19,
  },
  {
    document_id: 'doc-mock',
    chunk_id: 'c2',
    char_start: 22,
    char_end: 38,
    snippet: 'reinforcing loop',
    start: 22,
    end: 38,
  },
]

interface Segment {
  text: string
  provenance?: Provenance
}

/** Split content into segments, marking those that fall within a provenance span. */
function buildSegments(content: string, spans: typeof MOCK_PROVENANCE): Segment[] {
  const sorted = [...spans].sort((a, b) => a.start - b.start)
  const segments: Segment[] = []
  let cursor = 0
  for (const span of sorted) {
    if (span.start > cursor) {
      segments.push({ text: content.slice(cursor, span.start) })
    }
    segments.push({
      text: content.slice(span.start, span.end),
      provenance: span,
    })
    cursor = span.end
  }
  if (cursor < content.length) {
    segments.push({ text: content.slice(cursor) })
  }
  return segments
}

/** Very small markdown line renderer: headings and bold. */
function renderLine(
  line: string,
  colors: ReturnType<typeof useTheme>['colors'],
  segments: Segment[],
  onProvenance: (p: Provenance) => void,
  keyBase: string,
) {
  if (line.startsWith('# ')) {
    return (
      <Text key={keyBase} style={[styles.h1, { color: colors.text }]}>
        {renderInline(line.slice(2), colors, segments, onProvenance, keyBase)}
      </Text>
    )
  }
  if (line.startsWith('## ')) {
    return (
      <Text key={keyBase} style={[styles.h2, { color: colors.text }]}>
        {renderInline(line.slice(3), colors, segments, onProvenance, keyBase)}
      </Text>
    )
  }
  if (line.trim() === '') {
    return <View key={keyBase} style={styles.spacer} />
  }
  return (
    <Text key={keyBase} style={[styles.para, { color: colors.text }]}>
      {renderInline(line, colors, segments, onProvenance, keyBase)}
    </Text>
  )
}

/** Render inline bold (**text**) and provenance highlights. */
function renderInline(
  text: string,
  colors: ReturnType<typeof useTheme>['colors'],
  segments: Segment[],
  onProvenance: (p: Provenance) => void,
  keyBase: string,
): React.ReactNode[] {
  // First, split on bold markers.
  const boldParts = text.split(/(\*\*[^*]+\*\*)/g)
  return boldParts.map((part, i) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return (
        <Text key={`${keyBase}-b${i}`} style={{ fontWeight: '700' }}>
          {part.slice(2, -2)}
        </Text>
      )
    }
    // Within non-bold text, highlight provenance segments that match.
    const matched = segments.filter((s) => s.provenance && part.includes(s.text))
    if (matched.length === 0) {
      return <Text key={`${keyBase}-t${i}`}>{part}</Text>
    }
    // Split part by matched segment texts.
    let remaining = part
    const out: React.ReactNode[] = []
    let idx = 0
    for (const m of matched) {
      const pos = remaining.indexOf(m.text)
      if (pos > 0) {
        out.push(<Text key={`${keyBase}-s${i}-${idx++}`}>{remaining.slice(0, pos)}</Text>)
      }
      out.push(
        <Pressable
          key={`${keyBase}-p${i}-${idx++}`}
          onPress={() => m.provenance && onProvenance(m.provenance)}
        >
          <Text style={[styles.highlight, { backgroundColor: colors.primary + '33', color: colors.primary }]}>
            {m.text}
          </Text>
        </Pressable>,
      )
      remaining = remaining.slice(pos + m.text.length)
    }
    if (remaining) {
      out.push(<Text key={`${keyBase}-r${i}`}>{remaining}</Text>)
    }
    return <React.Fragment key={`${keyBase}-f${i}`}>{out}</React.Fragment>
  })
}

export function DocumentViewScreen({ route }: Props) {
  const { colors } = useTheme()
  const projectId = route.params?.projectId ?? 'demo-1'
  const docId = route.params?.documentId ?? 'doc-mock'

  const [doc, setDoc] = useState<Document>(MOCK_DOC)
  const [activeProvenance, setActiveProvenance] = useState<Provenance | null>(null)

  useEffect(() => {
    let active = true
    api.getDocument(projectId, docId)
      .then((d) => { if (active) setDoc(d) })
      .catch(() => { /* keep mock */ })
    return () => { active = false }
  }, [projectId, docId])

  const segments = buildSegments(doc.content, MOCK_PROVENANCE)
  const lines = doc.content.split('\n')

  return (
    <View style={[styles.container, { backgroundColor: colors.background }]} testID="document-screen">
      <View style={[styles.header, { borderBottomColor: colors.surfaceBorder }]}>
        <Text style={[styles.filename, { color: colors.text }]} numberOfLines={1}>
          {doc.filename}
        </Text>
        <Text style={[styles.fmt, { color: colors.textSecondary }]}>{doc.format}</Text>
      </View>

      <ScrollView contentContainerStyle={styles.body}>
        {lines.map((line, i) =>
          renderLine(line, colors, segments, setActiveProvenance, `l${i}`),
        )}
      </ScrollView>

      {activeProvenance && (
        <View style={[styles.provenanceBar, { backgroundColor: colors.surface, borderTopColor: colors.surfaceBorder }]}>
          <Text style={[styles.provenanceTitle, { color: colors.textSecondary }]}>
            PROVENANCE
          </Text>
          <Text style={[styles.provenanceSnippet, { color: colors.text }]}>
            “{activeProvenance.snippet}”
          </Text>
          <Text style={[styles.provenanceMeta, { color: colors.textSecondary }]}>
            doc {activeProvenance.document_id} · chunk {activeProvenance.chunk_id} · chars {activeProvenance.char_start}–{activeProvenance.char_end}
          </Text>
          <Pressable onPress={() => setActiveProvenance(null)} hitSlop={12}>
            <Text style={[styles.closeProvenance, { color: colors.primary }]}>Dismiss</Text>
          </Pressable>
        </View>
      )}
    </View>
  )
}

const styles = StyleSheet.create({
  container: { flex: 1 },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 16,
    paddingVertical: 12,
    borderBottomWidth: 1,
  },
  filename: { fontSize: 15, fontWeight: '600', flex: 1 },
  fmt: { fontSize: 12 },
  body: { padding: 16, paddingBottom: 80 },
  h1: { fontSize: 24, fontWeight: '700', marginBottom: 8 },
  h2: { fontSize: 19, fontWeight: '700', marginTop: 8, marginBottom: 6 },
  para: { fontSize: 15, lineHeight: 22 },
  spacer: { height: 10 },
  highlight: {
    borderRadius: 4,
    paddingHorizontal: 2,
    fontWeight: '600',
  },
  provenanceBar: {
    borderTopWidth: 1,
    paddingHorizontal: 16,
    paddingVertical: 14,
    gap: 4,
  },
  provenanceTitle: { fontSize: 11, fontWeight: '600', letterSpacing: 1 },
  provenanceSnippet: { fontSize: 14, fontStyle: 'italic' },
  provenanceMeta: { fontSize: 11 },
  closeProvenance: { fontSize: 13, fontWeight: '600', marginTop: 4 },
})
