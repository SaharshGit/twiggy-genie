import { useEffect, useState } from 'react'
import { type Answers, api, ApiError, messageOf, type Profile, session } from './api'
import { go, usePath } from './navigation'
import { AccountPage } from './pages/AccountPage'
import { ChatPage } from './pages/ChatPage'
import { ConnectPage } from './pages/ConnectPage'
import { ProfilePage } from './pages/ProfilePage'
import { Button, Problem } from './ui'

export function App() {
  const path = usePath()
  const [loggedIn, setLoggedIn] = useState(session.exists)
  const [profile, setProfile] = useState<Profile | null>(null)
  const [problem, setProblem] = useState('')
  const [attempt, setAttempt] = useState(0)

  function leave() {
    session.end()
    setLoggedIn(false)
    setProfile(null)
    go('/login', { replace: true })
  }

  async function logOut() {
    await api.logOut().catch(() => {}) // even if this fails, this browser forgets the token
    leave()
  }

  useEffect(() => {
    if (!loggedIn) return
    let current = true
    setProblem('')
    api.profile().then(
      (loaded) => current && setProfile(loaded),
      (error) => {
        if (!current) return
        if (error instanceof ApiError && error.status === 401)
          leave() // the token ran out after 30 days
        else setProblem(messageOf(error))
      },
    )
    return () => {
      current = false
    }
  }, [loggedIn, attempt])

  // Where someone may be depends on who they are: log in first, then the profile, then the chat.
  const unfinished = profile !== null && profile.missing.length > 0
  let page = path
  if (!loggedIn) page = path === '/signup' || path === '/guest' ? path : '/login'
  else if (unfinished) page = '/profile'
  else if (path !== '/profile' && path !== '/connect') page = '/'
  useEffect(() => {
    if (page !== path) go(page as '/', { replace: true })
  }, [page, path])

  if (!loggedIn) {
    const start = (token: string) => {
      session.start(token)
      setLoggedIn(true)
    }
    if (page === '/guest')
      return <ProfilePage isGuest onSave={async (answers) => start((await api.startAsGuest(answers)).token)} />
    return <AccountPage key={page} isNew={page === '/signup'} onDone={start} />
  }
  async function save(answers: Answers) {
    try {
      setProfile(await api.saveProfile(answers))
      go('/')
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) leave()
      else throw error // the page shows it
    }
  }

  if (problem)
    return (
      <main className="mx-auto flex max-w-md flex-col gap-5 px-5 pt-32">
        <Problem>{problem}</Problem>
        <Button onClick={() => setAttempt(attempt + 1)}>Try again</Button>
      </main>
    )
  if (!profile)
    return (
      <p role="status" className="pt-32 text-center text-soft">
        Loading
      </p>
    )
  if (page === '/profile') return <ProfilePage profile={profile} isNew={unfinished} onSave={save} onLogOut={logOut} />
  if (page === '/connect') return <ConnectPage />
  return <ChatPage profile={profile} onExpired={leave} />
}
