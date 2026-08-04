/**
 * SpellcheckMark — a TipTap extension that decorates spellcheck errors
 * with a wavy underline using ProseMirror inline decorations.
 *
 * Decorations are non-destructive (they don't modify the document) and
 * are recomputed whenever the spellcheck errors prop changes. This is
 * the recommended approach for spellcheck-style highlighting in TipTap.
 */

import { Extension } from '@tiptap/core'
import { Plugin, PluginKey } from '@tiptap/pm/state'
import { Decoration, DecorationSet } from '@tiptap/pm/view'

const spellcheckKey = new PluginKey<DecorationSet>('spellcheck')

export interface SpellcheckDecorationError {
  char_start: number
  char_end: number
  type: 'spelling' | 'grammar'
}

/**
 * Map a flat-text character offset to a ProseMirror doc position by
 * walking the document and accumulating text length. Returns -1 if the
 * offset is out of range.
 */
function flatOffsetToPos(doc: import('@tiptap/pm/model').Node, offset: number): number {
  let pos = 0
  let found = -1
  doc.descendants((node, nodePos) => {
    if (found !== -1) return false
    if (node.isText) {
      const len = node.text?.length ?? 0
      if (pos + len >= offset) {
        found = nodePos + (offset - pos)
        return false
      }
      pos += len
    } else if (node.isBlock) {
      // Block boundaries contribute a newline-equivalent to flat text.
      // We count them as 1 char to align with textBetween's '\n' separator.
      if (pos === offset) {
        found = nodePos
        return false
      }
      pos += 1
    }
    return true
  })
  return found
}

export interface SpellcheckMarkOptions {
  errors: SpellcheckDecorationError[]
}

export const SpellcheckMark = Extension.create<SpellcheckMarkOptions>({
  name: 'spellcheckMark',

  addOptions() {
    return {
      errors: [],
    }
  },

  addProseMirrorPlugins() {
    const errors = this.options.errors
    return [
      new Plugin<DecorationSet>({
        key: spellcheckKey,
        state: {
          init(_, { doc }) {
            return buildDecorations(doc, errors)
          },
          apply(tr, old) {
            if (tr.docChanged) {
              return buildDecorations(tr.doc, errors)
            }
            return old
          },
        },
        props: {
          decorations(state) {
            return spellcheckKey.getState(state)
          },
        },
      }),
    ]
  },
})

/** Build a DecorationSet from the spellcheck errors. */
function buildDecorations(
  doc: import('@tiptap/pm/model').Node,
  errors: SpellcheckDecorationError[],
): DecorationSet {
  if (!errors || errors.length === 0) {
    return DecorationSet.empty
  }
  const decos: Decoration[] = []
  for (const err of errors) {
    const from = flatOffsetToPos(doc, err.char_start)
    const to = flatOffsetToPos(doc, err.char_end)
    if (from === -1 || to === -1 || to <= from) continue
    const cls = err.type === 'grammar' ? 'spellcheck-grammar-mark' : 'spellcheck-error-mark'
    decos.push(Decoration.inline(from, to, { class: cls }))
  }
  return DecorationSet.create(doc, decos)
}

export default SpellcheckMark
