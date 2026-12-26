// Log in and create an account: one page, because only the words and the request differ.
import { type SyntheticEvent, useState } from 'react'
import { api, messageOf } from '../api'
import { Link } from '../navigation'
import { Button, Field, fieldStyle, Logo, Problem } from '../ui'

export function AccountPage({ isNew, onDone }: { isNew: boolean; onDone: (token: string) => void }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [problem, setProblem] = useState('')
  const [busy, setBusy] = useState(false)
  const title = isNew ? 'Create account' : 'Log in'

  async function submit(event: SyntheticEvent) {
    event.preventDefault()
    setBusy(true)
    setProblem('')
    try {
      onDone((await (isNew ? api.signUp : api.logIn)(email, password)).token)
    } catch (error) {
      setProblem(messageOf(error))
      setBusy(false)
    }
  }

  return (
    <main className="mx-auto min-h-dvh max-w-300 px-5 pt-12 pb-10 lg:pt-14">
      <Logo />
      <div className="mt-9 grid gap-8 lg:mt-18 lg:grid-cols-[1fr_31.25rem] lg:gap-32">
        <div className="lg:pt-22">
          <h1 className="max-w-lg text-[2.125rem] leading-[1.1] lg:text-[3.5rem]">
            Say what you feel like eating. Genie orders it.
          </h1>
          <p className="mt-4 max-w-lg text-soft lg:mt-6 lg:text-lg">
            Tell Genie your diet and allergies once. It checks every dish against them, and never orders until you say
            yes.
          </p>
          <div aria-hidden className="mt-14 hidden lg:block">
            <p className="w-fit rounded-full bg-sand px-6 py-3">Kuch teekha, 300 ke andar</p>
            <p className="mt-5 flex items-center gap-3 text-soft">
              <span className="size-2.5 rounded-full bg-ok" />
              Found Mysore Masala Dosa for ₹272, 17 minutes away
            </p>
          </div>
        </div>

        <form
          onSubmit={submit}
          className="flex flex-col gap-5 lg:rounded-3xl lg:border lg:border-line lg:bg-card lg:p-12"
        >
          <h2 className="text-2xl lg:text-3xl">{title}</h2>
          <Field label="Email">
            <input
              type="email"
              required
              maxLength={254}
              autoComplete="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              className={fieldStyle}
            />
          </Field>
          <Field label="Password">
            <input
              type="password"
              required
              minLength={isNew ? 8 : undefined}
              maxLength={128}
              autoComplete={isNew ? 'new-password' : 'current-password'}
              placeholder={isNew ? 'At least 8 characters' : undefined}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              className={fieldStyle}
            />
          </Field>
          {problem && <Problem>{problem}</Problem>}
          <Button disabled={busy} className="mt-1">
            {busy ? 'One moment' : title}
          </Button>
          <Link to={isNew ? '/login' : '/signup'} className="py-2 text-center font-bold text-main hover:underline">
            {isNew ? 'Have an account? Log in' : 'New here? Create an account'}
          </Link>
          <div className="border-t border-line pt-6 text-center">
            <Link
              to="/guest"
              className="grid h-13 place-items-center rounded-full border border-field bg-card font-bold hover:border-main"
            >
              Try it as a guest
            </Link>
            <p className="mt-3 text-sm text-soft">No email needed</p>
          </div>
        </form>
      </div>
    </main>
  )
}
