/** EditorToolbar — formatting buttons for the TipTap editor.
 *
 * Icons from lucide-react. Active state highlighting for toolbar buttons.
 * Read-only mode hides the toolbar entirely.
 */

import type { Editor } from '@tiptap/react'
import {
  Bold,
  Italic,
  Heading1,
  Heading2,
  Heading3,
  List,
  ListOrdered,
  ListTodo,
  Quote,
  Code,
  Link2,
  Sigma,
  Undo2,
  Redo2,
  Strikethrough,
  Table as TableIcon,
  Image as ImageIcon,
} from 'lucide-react'

interface EditorToolbarProps {
  editor: Editor | null
}

interface ToolbarButton {
  label: string
  icon: typeof Bold
  isActive: (editor: Editor) => boolean
  onClick: (editor: Editor) => void
  canRun?: (editor: Editor) => boolean
}

const BUTTONS: ToolbarButton[] = [
  {
    label: 'Bold',
    icon: Bold,
    isActive: (e) => e.isActive('bold'),
    onClick: (e) => e.chain().focus().toggleBold().run(),
    canRun: (e) => e.can().chain().focus().toggleBold().run(),
  },
  {
    label: 'Italic',
    icon: Italic,
    isActive: (e) => e.isActive('italic'),
    onClick: (e) => e.chain().focus().toggleItalic().run(),
    canRun: (e) => e.can().chain().focus().toggleItalic().run(),
  },
  {
    label: 'Strikethrough',
    icon: Strikethrough,
    isActive: (e) => e.isActive('strike'),
    onClick: (e) => e.chain().focus().toggleStrike().run(),
    canRun: (e) => e.can().chain().focus().toggleStrike().run(),
  },
  {
    label: 'Heading 1',
    icon: Heading1,
    isActive: (e) => e.isActive('heading', { level: 1 }),
    onClick: (e) => e.chain().focus().toggleHeading({ level: 1 }).run(),
    canRun: (e) => e.can().chain().focus().toggleHeading({ level: 1 }).run(),
  },
  {
    label: 'Heading 2',
    icon: Heading2,
    isActive: (e) => e.isActive('heading', { level: 2 }),
    onClick: (e) => e.chain().focus().toggleHeading({ level: 2 }).run(),
    canRun: (e) => e.can().chain().focus().toggleHeading({ level: 2 }).run(),
  },
  {
    label: 'Heading 3',
    icon: Heading3,
    isActive: (e) => e.isActive('heading', { level: 3 }),
    onClick: (e) => e.chain().focus().toggleHeading({ level: 3 }).run(),
    canRun: (e) => e.can().chain().focus().toggleHeading({ level: 3 }).run(),
  },
  {
    label: 'Bullet list',
    icon: List,
    isActive: (e) => e.isActive('bulletList'),
    onClick: (e) => e.chain().focus().toggleBulletList().run(),
    canRun: (e) => e.can().chain().focus().toggleBulletList().run(),
  },
  {
    label: 'Ordered list',
    icon: ListOrdered,
    isActive: (e) => e.isActive('orderedList'),
    onClick: (e) => e.chain().focus().toggleOrderedList().run(),
    canRun: (e) => e.can().chain().focus().toggleOrderedList().run(),
  },
  {
    label: 'Task list',
    icon: ListTodo,
    isActive: (e) => e.isActive('taskList'),
    onClick: (e) => e.chain().focus().toggleTaskList().run(),
    canRun: (e) => e.can().chain().focus().toggleTaskList().run(),
  },
  {
    label: 'Blockquote',
    icon: Quote,
    isActive: (e) => e.isActive('blockquote'),
    onClick: (e) => e.chain().focus().toggleBlockquote().run(),
    canRun: (e) => e.can().chain().focus().toggleBlockquote().run(),
  },
  {
    label: 'Code block',
    icon: Code,
    isActive: (e) => e.isActive('codeBlock'),
    onClick: (e) => e.chain().focus().toggleCodeBlock().run(),
    canRun: (e) => e.can().chain().focus().toggleCodeBlock().run(),
  },
  {
    label: 'Insert link',
    icon: Link2,
    isActive: (e) => e.isActive('link'),
    onClick: (e) => {
      const prev = e.getAttributes('link').href as string | undefined
      const url = window.prompt('Enter URL:', prev ?? 'https://')
      if (url === null) return
      if (url === '') {
        e.chain().focus().extendMarkRange('link').unsetLink().run()
        return
      }
      e.chain().focus().extendMarkRange('link').setLink({ href: url }).run()
    },
  },
  {
    label: 'Insert math',
    icon: Sigma,
    isActive: (e) => e.isActive('math'),
    onClick: (e) => {
      const tex = window.prompt('Enter LaTeX expression:', 'E = mc^2')
      if (tex === null || tex === '') return
      e.chain().focus().insertContent({ type: 'math', attrs: { tex, displayMode: false } }).run()
    },
  },
  {
    label: 'Insert block math',
    icon: Sigma,
    isActive: (e) => e.isActive('mathBlock'),
    onClick: (e) => {
      const tex = window.prompt('Enter block LaTeX expression:', '\\sum_{i=1}^{n} i = \\frac{n(n+1)}{2}')
      if (tex === null || tex === '') return
      e.chain().focus().insertContent({ type: 'mathBlock', attrs: { tex } }).run()
    },
  },
  {
    label: 'Insert table',
    icon: TableIcon,
    isActive: (e) => e.isActive('table'),
    onClick: (e) =>
      e.chain().focus().insertTable({ rows: 3, cols: 3, withHeaderRow: true }).run(),
    canRun: (e) => e.can().chain().focus().insertTable({ rows: 3, cols: 3, withHeaderRow: true }).run(),
  },
  {
    label: 'Insert image',
    icon: ImageIcon,
    isActive: (e) => e.isActive('image'),
    onClick: (e) => {
      const url = window.prompt('Enter image URL:', 'https://')
      if (url === null || url === '') return
      e.chain().focus().setImage({ src: url }).run()
    },
  },
]

const HISTORY_BUTTONS: ToolbarButton[] = [
  {
    label: 'Undo',
    icon: Undo2,
    isActive: () => false,
    onClick: (e) => e.chain().focus().undo().run(),
    canRun: (e) => e.can().chain().focus().undo().run(),
  },
  {
    label: 'Redo',
    icon: Redo2,
    isActive: () => false,
    onClick: (e) => e.chain().focus().redo().run(),
    canRun: (e) => e.can().chain().focus().redo().run(),
  },
]

export function EditorToolbar({ editor }: EditorToolbarProps) {
  if (!editor) return null

  return (
    <div className="editor-toolbar" role="toolbar" aria-label="Formatting toolbar">
      {BUTTONS.map((btn) => {
        const Icon = btn.icon
        const active = btn.isActive(editor)
        const disabled = btn.canRun ? !btn.canRun(editor) : false
        return (
          <button
            key={btn.label}
            type="button"
            className={`toolbar-btn ${active ? 'active' : ''}`}
            aria-label={btn.label}
            aria-pressed={active}
            title={btn.label}
            disabled={disabled}
            onClick={() => btn.onClick(editor)}
          >
            <Icon size={16} />
          </button>
        )
      })}
      <span className="toolbar-divider" aria-hidden="true" />
      {HISTORY_BUTTONS.map((btn) => {
        const Icon = btn.icon
        const disabled = btn.canRun ? !btn.canRun(editor) : false
        return (
          <button
            key={btn.label}
            type="button"
            className="toolbar-btn"
            aria-label={btn.label}
            title={btn.label}
            disabled={disabled}
            onClick={() => btn.onClick(editor)}
          >
            <Icon size={16} />
          </button>
        )
      })}
    </div>
  )
}

export default EditorToolbar
