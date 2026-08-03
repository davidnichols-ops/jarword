/** GraphViewScreen — simplified graph view as a list of nodes with connections.
 *
 * Includes a search bar and a detail panel when a node is tapped. Data is
 * mocked for the stub; the api client is wired up but failures fall back.
 */

import React, { useEffect, useMemo, useState } from 'react'
import {
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native'
import type { NativeStackScreenProps } from '@react-navigation/native-stack'

import { useTheme } from '../components/ThemeContext'
import { NodeCard } from '../components/NodeCard'
import { api } from '../api/client'
import type { CogGraph, Edge, Node } from '../types'
import type { RootStackParamList } from '../App'

type Props = NativeStackScreenProps<RootStackParamList, 'GraphView'>

/** Mock graph used in stub mode. */
const MOCK_GRAPH: CogGraph = {
  id: 'graph-mock',
  project_id: 'demo-1',
  parent_id: null,
  document_ids: ['doc-1'],
  nodes: [
    { id: 'n1', label: 'Causal Loop', kind: 'concept', content: 'A feedback structure where outputs circle back as inputs.', provenance: [], confidence: 0.92, attributes: {}, created_at: '', updated_at: '' },
    { id: 'n2', label: 'Reinforcing Loop', kind: 'concept', content: 'A loop where change in one direction causes further change in the same direction.', provenance: [], confidence: 0.88, attributes: {}, created_at: '', updated_at: '' },
    { id: 'n3', label: 'System Dynamics', kind: 'method', content: 'Study of complex systems over time using stocks, flows, and feedback loops.', provenance: [], confidence: 0.95, attributes: {}, created_at: '', updated_at: '' },
    { id: 'n4', label: 'Delay causes oscillation', kind: 'claim', content: 'Delays in feedback loops tend to produce oscillatory behavior.', provenance: [], confidence: 0.81, attributes: {}, created_at: '', updated_at: '' },
    { id: 'n5', label: 'Stock-and-flow model', kind: 'tool', content: 'A formal modeling approach using accumulations (stocks) and rates (flows).', provenance: [], confidence: 0.9, attributes: {}, created_at: '', updated_at: '' },
  ],
  edges: [
    { id: 'e1', src: 'n2', dst: 'n1', kind: 'part_of', provenance: [], confidence: 0.9, attributes: {}, created_at: '', updated_at: '' },
    { id: 'e2', src: 'n3', dst: 'n1', kind: 'produces', provenance: [], confidence: 0.85, attributes: {}, created_at: '', updated_at: '' },
    { id: 'e3', src: 'n4', dst: 'n1', kind: 'supports', provenance: [], confidence: 0.78, attributes: {}, created_at: '', updated_at: '' },
    { id: 'e4', src: 'n5', dst: 'n3', kind: 'implements', provenance: [], confidence: 0.88, attributes: {}, created_at: '', updated_at: '' },
  ],
  meta: { model: 'stub', prompt_id: 'stub', extracted_at: '', provider: 'local', method: 'mock' },
  created_at: '',
  node_count: 5,
  edge_count: 4,
}

export function GraphViewScreen({ route }: Props) {
  const { colors } = useTheme()
  const projectId = route.params?.projectId ?? 'demo-1'

  const [graph, setGraph] = useState<CogGraph>(MOCK_GRAPH)
  const [query, setQuery] = useState('')
  const [selected, setSelected] = useState<Node | null>(null)

  useEffect(() => {
    let active = true
    api.getHeadGraph(projectId)
      .then((g) => { if (active) setGraph(g) })
      .catch(() => { /* keep mock */ })
    return () => { active = false }
  }, [projectId])

  const filteredNodes = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return graph.nodes
    return graph.nodes.filter(
      (n) =>
        n.label.toLowerCase().includes(q) ||
        n.kind.toLowerCase().includes(q) ||
        n.content.toLowerCase().includes(q),
    )
  }, [graph.nodes, query])

  /** Edges connected to a given node id (either direction). */
  const connectionsFor = (nodeId: string): { edge: Edge; other: Node | undefined }[] => {
    return graph.edges
      .filter((e) => e.src === nodeId || e.dst === nodeId)
      .map((edge) => {
        const otherId = edge.src === nodeId ? edge.dst : edge.src
        return { edge, other: graph.nodes.find((n) => n.id === otherId) }
      })
  }

  return (
    <View style={[styles.container, { backgroundColor: colors.background }]} testID="graph-screen">
      {/* Search bar */}
      <View
        style={[styles.searchBar, { backgroundColor: colors.surface, borderColor: colors.surfaceBorder }]}
      >
        <Text style={styles.searchIcon}>🔍</Text>
        <TextInput
          value={query}
          onChangeText={setQuery}
          placeholder="Search nodes…"
          placeholderTextColor={colors.textSecondary}
          style={[styles.searchInput, { color: colors.text }]}
          testID="node-search-input"
        />
      </View>

      {/* Node list */}
      <ScrollView contentContainerStyle={styles.list}>
        <Text style={[styles.meta, { color: colors.textSecondary }]}>
          {filteredNodes.length} of {graph.nodes.length} nodes · {graph.edges.length} edges
        </Text>
        {filteredNodes.map((node) => (
          <NodeCard
            key={node.id}
            node={node}
            showContent
            onPress={(n) => setSelected(n)}
          />
        ))}
      </ScrollView>

      {/* Node detail modal */}
      <Modal
        visible={selected !== null}
        transparent
        animationType="slide"
        onRequestClose={() => setSelected(null)}
      >
        <View style={styles.modalOverlay}>
          <View
            style={[styles.modalCard, { backgroundColor: colors.surface, borderColor: colors.surfaceBorder }]}
          >
            {selected && (
              <>
                <View style={styles.modalHeader}>
                  <Text style={[styles.modalTitle, { color: colors.text }]}>
                    {selected.label}
                  </Text>
                  <Pressable onPress={() => setSelected(null)} hitSlop={12}>
                    <Text style={[styles.closeBtn, { color: colors.textSecondary }]}>✕</Text>
                  </Pressable>
                </View>
                <Text style={[styles.modalKind, { color: colors.kindColors[selected.kind] ?? colors.textSecondary }]}>
                  {selected.kind}
                </Text>
                {selected.content ? (
                  <Text style={[styles.modalContent, { color: colors.text }]}>
                    {selected.content}
                  </Text>
                ) : null}
                <Text style={[styles.connectionsTitle, { color: colors.textSecondary }]}>
                  CONNECTIONS
                </Text>
                {connectionsFor(selected.id).map(({ edge, other }) => (
                  <View key={edge.id} style={styles.connectionRow}>
                    <Text style={[styles.edgeKind, { color: colors.textSecondary }]}>
                      {edge.kind}
                    </Text>
                    <Text style={[styles.edgeTarget, { color: colors.text }]}>
                      {other?.label ?? (edge.src === selected.id ? edge.dst : edge.src)}
                    </Text>
                  </View>
                ))}
                {connectionsFor(selected.id).length === 0 && (
                  <Text style={[styles.empty, { color: colors.textSecondary }]}>
                    No connections.
                  </Text>
                )}
              </>
            )}
          </View>
        </View>
      </Modal>
    </View>
  )
}

const styles = StyleSheet.create({
  container: { flex: 1 },
  searchBar: {
    flexDirection: 'row',
    alignItems: 'center',
    borderWidth: 1,
    borderRadius: 10,
    paddingHorizontal: 12,
    marginHorizontal: 16,
    marginVertical: 12,
    gap: 8,
  },
  searchIcon: { fontSize: 16 },
  searchInput: { flex: 1, paddingVertical: 10, fontSize: 15 },
  list: { paddingHorizontal: 16, paddingBottom: 32 },
  meta: { fontSize: 12, marginBottom: 8 },
  modalOverlay: {
    flex: 1,
    justifyContent: 'flex-end',
    backgroundColor: 'rgba(0,0,0,0.4)',
  },
  modalCard: {
    borderTopLeftRadius: 20,
    borderTopRightRadius: 20,
    borderWidth: 1,
    padding: 20,
    paddingBottom: 40,
  },
  modalHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 4,
  },
  modalTitle: { fontSize: 18, fontWeight: '700', flex: 1 },
  closeBtn: { fontSize: 18 },
  modalKind: {
    fontSize: 12,
    fontWeight: '600',
    textTransform: 'uppercase',
    letterSpacing: 0.5,
    marginBottom: 12,
  },
  modalContent: { fontSize: 14, lineHeight: 20, marginBottom: 16 },
  connectionsTitle: {
    fontSize: 11,
    fontWeight: '600',
    letterSpacing: 1,
    marginBottom: 8,
  },
  connectionRow: {
    flexDirection: 'row',
    gap: 10,
    paddingVertical: 6,
  },
  edgeKind: { fontSize: 13, fontStyle: 'italic' },
  edgeTarget: { fontSize: 13, fontWeight: '600' },
  empty: { fontSize: 13 },
})
