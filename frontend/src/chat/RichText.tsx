// The models write simple Markdown: **bold** and lists. This shows those, and anything else as plain text. It never
// creates HTML or links from what a model wrote.
import type { ReactNode } from 'react'

const BULLET = /^\s*[-*•]\s+/
const NUMBER = /^\s*\d+[.)]\s+/

export function RichText({ text }: { text: string }) {
  const blocks: { kind: 'text' | 'bullets' | 'numbers'; lines: string[] }[] = []
  let gap = true // an empty line starts a new paragraph, but doesn't split a list
  for (const line of text.split('\n')) {
    if (!line.trim()) {
      gap = true
      continue
    }
    const kind = BULLET.test(line) ? 'bullets' : NUMBER.test(line) ? 'numbers' : 'text'
    const last = blocks.at(-1)
    const content = kind === 'text' ? line.replace(/^#+\s+/, '') : line.replace(kind === 'bullets' ? BULLET : NUMBER, '')
    if (last?.kind === kind && !(gap && kind === 'text')) last.lines.push(content)
    else blocks.push({ kind, lines: [content] })
    gap = false
  }
  return (
    <div className="flex flex-col gap-3 leading-relaxed wrap-anywhere">
      {blocks.map(({ kind, lines }, n) => {
        if (kind === 'text')
          return (
            <p key={n} className="whitespace-pre-line">
              {bold(lines.join('\n'))}
            </p>
          )
        const List = kind === 'bullets' ? 'ul' : 'ol'
        return (
          <List key={n} className={`flex flex-col gap-1 pl-5 ${kind === 'bullets' ? 'list-disc' : 'list-decimal'}`}>
            {lines.map((line, m) => (
              <li key={m}>{bold(line)}</li>
            ))}
          </List>
        )
      })}
    </div>
  )
}

const bold = (text: string): ReactNode[] =>
  text.split(/\*\*(.+?)\*\*/).map((part, n) => (n % 2 ? <strong key={n}>{part}</strong> : part))
