/** Markdown serialization — converts TipTap JSON content to markdown.
 *
 * Supports: paragraphs, headings, bold, italic, strike, code, code blocks,
 * bullet/ordered lists, task lists, blockquotes, links, and math nodes.
 */

import type { JSONContent } from '@tiptap/core'

/** Convert TipTap JSON content to a markdown string. */
export function contentToMarkdown(content: JSONContent): string {
  if (!content || !content.content) return ''
  return content.content.map((node) => nodeToMarkdown(node)).join('\n\n').trim()
}

function nodeToMarkdown(node: JSONContent, indent = 0): string {
  if (!node) return ''
  switch (node.type) {
    case 'paragraph':
      return inlineChildren(node, indent)
    case 'heading': {
      const level = (node.attrs?.level as number) ?? 1
      const prefix = '#'.repeat(Math.min(Math.max(level, 1), 6))
      return `${prefix} ${inlineChildren(node, indent)}`
    }
    case 'bulletList':
      return listChildren(node, '-', indent)
    case 'orderedList':
      return listChildren(node, '1.', indent)
    case 'taskList':
      return taskListChildren(node, indent)
    case 'listItem':
      return inlineChildren(node, indent)
    case 'taskItem': {
      const checked = (node.attrs?.checked as boolean) ?? false
      const text = inlineChildren(node, indent)
      return `- [${checked ? 'x' : ' '}] ${text}`
    }
    case 'blockquote': {
      const inner = childrenToMarkdown(node, indent)
      return inner
        .split('\n')
        .map((line) => `> ${line}`)
        .join('\n')
    }
    case 'codeBlock': {
      const lang = (node.attrs?.language as string) ?? ''
      const text = textContent(node)
      return '```' + lang + '\n' + text + '\n```'
    }
    case 'math':
      return `$${(node.attrs?.tex as string) ?? ''}$`
    case 'mathBlock':
      return `$$${(node.attrs?.tex as string) ?? ''}$$`
    case 'doc':
      return childrenToMarkdown(node, indent)
    default:
      return inlineChildren(node, indent)
  }
}

function childrenToMarkdown(node: JSONContent, indent: number): string {
  if (!node.content) return ''
  return node.content.map((child) => nodeToMarkdown(child, indent)).join('\n\n')
}

function inlineChildren(node: JSONContent, indent: number): string {
  if (!node.content) return textContent(node)
  return node.content.map((child) => inlineToMarkdown(child)).join('')
}

function inlineToMarkdown(node: JSONContent): string {
  if (node.type === 'text') {
    let text = node.text ?? ''
    if (node.marks) {
      for (const mark of node.marks) {
        switch (mark.type) {
          case 'bold':
            text = `**${text}**`
            break
          case 'italic':
            text = `*${text}*`
            break
          case 'strike':
            text = `~~${text}~~`
            break
          case 'code':
            text = `\`${text}\``
            break
          case 'link': {
            const href = mark.attrs?.href as string
            text = `[${text}](${href})`
            break
          }
        }
      }
    }
    return text
  }
  if (node.type === 'math') {
    return `$${(node.attrs?.tex as string) ?? ''}$`
  }
  if (node.type === 'hardBreak') {
    return '\n'
  }
  return ''
}

function listChildren(node: JSONContent, marker: string, indent: number): string {
  if (!node.content) return ''
  const pad = '  '.repeat(indent)
  return node.content
    .map((item) => {
      if (item.type === 'listItem') {
        const inner = item.content ?? []
        const firstPara = inner.find((c) => c.type === 'paragraph')
        const text = firstPara ? inlineChildren(firstPara, indent) : ''
        const nested = inner
          .filter((c) => c.type === 'bulletList' || c.type === 'orderedList')
          .map((c) => nodeToMarkdown(c, indent + 1))
          .join('\n')
        const line = `${pad}${marker} ${text}`
        return nested ? `${line}\n${nested}` : line
      }
      return ''
    })
    .filter(Boolean)
    .join('\n')
}

function taskListChildren(node: JSONContent, indent: number): string {
  if (!node.content) return ''
  const pad = '  '.repeat(indent)
  return node.content
    .map((item) => {
      if (item.type === 'taskItem') {
        const checked = (item.attrs?.checked as boolean) ?? false
        const inner = item.content ?? []
        const firstPara = inner.find((c) => c.type === 'paragraph')
        const text = firstPara ? inlineChildren(firstPara, indent) : ''
        return `${pad}- [${checked ? 'x' : ' '}] ${text}`
      }
      return ''
    })
    .filter(Boolean)
    .join('\n')
}

function textContent(node: JSONContent): string {
  if (node.text) return node.text
  if (!node.content) return ''
  return node.content.map((child) => textContent(child)).join('')
}

/** Count words in a markdown/plain-text string. */
export function countWords(text: string): number {
  const trimmed = text.trim()
  if (!trimmed) return 0
  return trimmed.split(/\s+/).filter(Boolean).length
}

/** Extract plain text from TipTap JSON content (for word counting). */
export function contentToText(content: JSONContent): string {
  if (!content) return ''
  if (content.type === 'text') return content.text ?? ''
  if (!content.content) return ''
  return content.content.map((child) => contentToText(child)).join('')
}
