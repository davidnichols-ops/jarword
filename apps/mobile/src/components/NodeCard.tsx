/** NodeCard — card component for displaying a graph node.
 *
 * Shows: label, kind (with color chip), confidence bar, and optional content
 * preview. Tapping the card invokes onPress.
 */

import React from 'react'
import { Pressable, StyleSheet, Text, View } from 'react-native'

import { useTheme } from './ThemeContext'
import type { Node } from '../types'

interface NodeCardProps {
  node: Node
  onPress?: (node: Node) => void
  showContent?: boolean
}

export function NodeCard({ node, onPress, showContent = false }: NodeCardProps) {
  const { colors } = useTheme()
  const kindColor = colors.kindColors[node.kind] ?? colors.kindColors.other
  const confidencePct = Math.round((node.confidence ?? 0) * 100)

  return (
    <Pressable
      onPress={() => onPress?.(node)}
      style={({ pressed }) => [
        styles.card,
        { backgroundColor: colors.surface, borderColor: colors.surfaceBorder },
        pressed && styles.pressed,
      ]}
      testID={`node-card-${node.id}`}
    >
      <View style={styles.header}>
        <View style={[styles.kindChip, { backgroundColor: kindColor }]}>
          <Text style={styles.kindChipText}>{node.kind}</Text>
        </View>
        <Text style={[styles.label, { color: colors.text }]} numberOfLines={2}>
          {node.label}
        </Text>
      </View>

      {showContent && node.content ? (
        <Text
          style={[styles.content, { color: colors.textSecondary }]}
          numberOfLines={3}
        >
          {node.content}
        </Text>
      ) : null}

      <View style={styles.confidenceRow}>
        <Text style={[styles.confidenceLabel, { color: colors.textSecondary }]}>
          confidence
        </Text>
        <View
          style={[styles.confidenceTrack, { backgroundColor: colors.surfaceBorder }]}
        >
          <View
            style={[
              styles.confidenceFill,
              { width: `${confidencePct}%`, backgroundColor: kindColor },
            ]}
          />
        </View>
        <Text style={[styles.confidenceValue, { color: colors.textSecondary }]}>
          {confidencePct}%
        </Text>
      </View>
    </Pressable>
  )
}

const styles = StyleSheet.create({
  card: {
    borderRadius: 12,
    borderWidth: 1,
    padding: 14,
    marginVertical: 6,
  },
  pressed: {
    opacity: 0.7,
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    marginBottom: 8,
  },
  kindChip: {
    borderRadius: 6,
    paddingHorizontal: 8,
    paddingVertical: 3,
  },
  kindChipText: {
    color: '#ffffff',
    fontSize: 11,
    fontWeight: '600',
    textTransform: 'uppercase',
    letterSpacing: 0.5,
  },
  label: {
    flex: 1,
    fontSize: 15,
    fontWeight: '600',
    flexShrink: 1,
  },
  content: {
    fontSize: 13,
    lineHeight: 18,
    marginBottom: 8,
  },
  confidenceRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  confidenceLabel: {
    fontSize: 11,
  },
  confidenceTrack: {
    flex: 1,
    height: 6,
    borderRadius: 3,
    overflow: 'hidden',
  },
  confidenceFill: {
    height: '100%',
    borderRadius: 3,
  },
  confidenceValue: {
    fontSize: 11,
    fontWeight: '600',
    minWidth: 34,
    textAlign: 'right',
  },
})
