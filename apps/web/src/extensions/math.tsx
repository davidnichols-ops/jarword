/** Custom TipTap extensions for KaTeX math rendering.
 *
 * Two node types:
 * - `math` — inline math ($E=mc^2$), rendered inline with KaTeX
 * - `mathBlock` — display/block math ($$...$$), rendered as a centered block
 *
 * Both store the raw LaTeX in a `tex` attribute so it round-trips through
 * serialization. Rendering is done via a NodeView that uses the MathRenderer
 * React component.
 */

import { Node, mergeAttributes } from '@tiptap/core'
import { ReactNodeViewRenderer, type NodeViewProps } from '@tiptap/react'
import { MathRenderer } from '../components/MathRenderer'

/** Inline math node — renders LaTeX inline using KaTeX. */
export const Math = Node.create<{
  HTMLAttributes: Record<string, string>
}>({
  name: 'math',
  group: 'inline',
  inline: true,
  atom: true,
  selectable: true,
  marks: '',

  addOptions() {
    return {
      HTMLAttributes: {},
    }
  },

  addAttributes() {
    return {
      tex: {
        default: '',
        parseHTML: (el) => el.getAttribute('data-tex') ?? el.textContent ?? '',
        renderHTML: (attrs) => {
          if (!attrs.tex) return {}
          return { 'data-tex': attrs.tex as string }
        },
      },
      displayMode: {
        default: false,
        parseHTML: (el) => el.getAttribute('data-display') === 'true',
        renderHTML: (attrs) => {
          if (!attrs.displayMode) return {}
          return { 'data-display': 'true' }
        },
      },
    }
  },

  parseHTML() {
    return [
      {
        tag: 'span[data-type="math"]',
      },
    ]
  },

  renderHTML({ HTMLAttributes }) {
    return [
      'span',
      mergeAttributes(this.options.HTMLAttributes, HTMLAttributes, {
        'data-type': 'math',
      }),
    ]
  },

  addNodeView() {
    return ReactNodeViewRenderer(MathNodeView)
  },

  addCommands() {
    return {
      setMath:
        (attrs: { tex: string; displayMode?: boolean }) =>
        ({ commands }) => {
          return commands.insertContent({
            type: this.name,
            attrs: { tex: attrs.tex, displayMode: attrs.displayMode ?? false },
          })
        },
    }
  },
})

/** Block math node — renders LaTeX in display mode as a centered block. */
export const MathBlock = Node.create<{
  HTMLAttributes: Record<string, string>
}>({
  name: 'mathBlock',
  group: 'block',
  atom: true,
  selectable: true,
  marks: '',

  addOptions() {
    return {
      HTMLAttributes: {},
    }
  },

  addAttributes() {
    return {
      tex: {
        default: '',
        parseHTML: (el) => el.getAttribute('data-tex') ?? el.textContent ?? '',
        renderHTML: (attrs) => {
          if (!attrs.tex) return {}
          return { 'data-tex': attrs.tex as string }
        },
      },
    }
  },

  parseHTML() {
    return [
      {
        tag: 'div[data-type="math-block"]',
      },
    ]
  },

  renderHTML({ HTMLAttributes }) {
    return [
      'div',
      mergeAttributes(this.options.HTMLAttributes, HTMLAttributes, {
        'data-type': 'math-block',
      }),
    ]
  },

  addNodeView() {
    return ReactNodeViewRenderer(MathBlockNodeView)
  },

  addCommands() {
    return {
      setMathBlock:
        (attrs: { tex: string }) =>
        ({ commands }) => {
          return commands.insertContent({
            type: this.name,
            attrs: { tex: attrs.tex },
          })
        },
    }
  },
})

/** NodeView for inline math — renders via MathRenderer. */
function MathNodeView(props: NodeViewProps) {
  const { node } = props
  const tex = (node.attrs.tex as string) ?? ''
  const displayMode = (node.attrs.displayMode as boolean) ?? false
  return (
    <span data-type="math" className="math-node-view" contentEditable={false}>
      <MathRenderer tex={tex} displayMode={displayMode} />
    </span>
  )
}

/** NodeView for block math — renders via MathRenderer in display mode. */
function MathBlockNodeView(props: NodeViewProps) {
  const { node } = props
  const tex = (node.attrs.tex as string) ?? ''
  return (
    <div data-type="math-block" className="math-block-node-view" contentEditable={false}>
      <MathRenderer tex={tex} displayMode={true} />
    </div>
  )
}

// Augment the Commands interface so TypeScript knows about our commands
declare module '@tiptap/core' {
  interface Commands<ReturnType> {
    math: {
      setMath: (attrs: { tex: string; displayMode?: boolean }) => ReturnType
      setMathBlock: (attrs: { tex: string }) => ReturnType
    }
  }
}
