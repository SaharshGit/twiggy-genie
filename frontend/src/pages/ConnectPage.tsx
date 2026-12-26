// A token of their own for people who want to order from Claude or another AI assistant, through our MCP server.
import { useState } from 'react'
import { api, messageOf } from '../api'
import { Link } from '../navigation'
import { Button, Field, fieldStyle, Logo, Problem } from '../ui'

const ADDRESS = `${location.origin}/mcp`

const configFor = (token: string) =>
  JSON.stringify(
    {
      mcpServers: {
        twiggy: {
          command: 'npx',
          args: ['-y', 'mcp-remote', ADDRESS, '--transport', 'http-only', '--header', 'Authorization:${TWIGGY_AUTH}'],
          env: { TWIGGY_AUTH: `Bearer ${token}` },
        },
      },
    },
    null,
    2,
  )

export function ConnectPage() {
  const [token, setToken] = useState('')
  const [done, setDone] = useState('')
  const [problem, setProblem] = useState('')
  const [busy, setBusy] = useState(false)

  async function run(work: () => Promise<void>) {
    setBusy(true)
    setProblem('')
    setDone('')
    try {
      await work()
    } catch (error) {
      setProblem(messageOf(error))
    }
    setBusy(false)
  }

  const create = () => run(async () => setToken((await api.newToken()).token))
  const disconnect = () =>
    run(async () => {
      await api.endOtherTokens()
      setToken('')
      setDone('Done. Only this browser is still logged in.')
    })

  return (
    <>
      <header className="mx-auto flex h-17 items-center px-5 lg:border-b lg:border-line lg:px-8">
        <Logo />
        <Link to="/" className="ml-auto py-2 font-bold text-main hover:underline">
          Back to chat
        </Link>
      </header>
      <main className="mx-auto max-w-180 px-5 pt-3 pb-10 lg:pt-10">
        <h1 className="text-3xl lg:text-[2.5rem]">Connect an AI app</h1>
        <p className="mt-2 text-soft">
          Order from Claude, or any AI app that supports MCP, with your same profile, cart and orders. A token tells
          Twiggy that it's you.
        </p>

        {token && (
          <div className="mt-6 flex flex-col gap-5">
            <p className="rounded-[14px] bg-sand px-4 py-3">
              Copy these now: we can't show the token again. Anyone who has it can order as you, so keep it private. It
              works for 30 days.
            </p>
            <Copy label="Address" text={ADDRESS} />
            <Copy label="Authorization header" text={`Bearer ${token}`} />
            <details className="rounded-[14px] border border-line bg-card px-4 py-3">
              <summary className="cursor-pointer font-bold">For Claude Desktop's config file</summary>
              <p className="my-3 text-sm text-soft">
                Needs Node.js. In Claude Desktop, open Settings, Developer, Edit Config. Paste this, then quit Claude and
                open it again.
              </p>
              <Copy label="Config" text={configFor(token)} long />
            </details>
          </div>
        )}

        {done && (
          <p role="status" className="mt-5 text-ok">
            {done}
          </p>
        )}
        {problem && (
          <div className="mt-5">
            <Problem>{problem}</Problem>
          </div>
        )}
        <div className="mt-6 flex flex-col items-start gap-3">
          {!token && (
            <Button type="button" disabled={busy} onClick={create} className="w-full lg:w-fit">
              Create a token
            </Button>
          )}
          <button type="button" disabled={busy} onClick={disconnect} className="py-2 text-left text-warn hover:underline">
            Disconnect AI apps and log out other devices
          </button>
        </div>
      </main>
    </>
  )
}

function Copy({ label, text, long }: { label: string; text: string; long?: boolean }) {
  const [copied, setCopied] = useState(false)

  async function copy() {
    await navigator.clipboard.writeText(text)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  return (
    <div className="flex items-end gap-2">
      <div className="min-w-0 flex-1">
        <Field label={label}>
          {long ? (
            <textarea readOnly rows={8} value={text} className={`${fieldStyle} h-auto py-3 font-mono text-sm`} />
          ) : (
            <input readOnly value={text} onFocus={(event) => event.target.select()} className={fieldStyle} />
          )}
        </Field>
      </div>
      <button
        type="button"
        aria-label={`Copy: ${label}`}
        onClick={copy}
        className="h-13 w-22 rounded-full border border-field bg-card font-bold hover:border-main"
      >
        {copied ? 'Copied' : 'Copy'}
      </button>
    </div>
  )
}
