// Every request to our API goes through here.

export type Diet = 'veg' | 'jain' | 'eggetarian' | 'nonveg'

export type Answers = {
  diet: Diet
  allergens: string[]
  city: string
  address: string
  budget: number | null
}

// null means "not answered yet". For allergens that is not the same as [], which means "no allergies".
export type Profile = { [Field in keyof Answers]: Answers[Field] | null } & { email: string | null; missing: string[] }

const TOKEN = 'twiggy-token'

export const session = {
  exists: () => localStorage.getItem(TOKEN) !== null,
  start: (token: string) => localStorage.setItem(TOKEN, token),
  end: () => localStorage.removeItem(TOKEN),
}

export class ApiError extends Error {
  status: number

  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

async function request(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<Response> {
  const headers: Record<string, string> = {}
  const token = localStorage.getItem(TOKEN)
  if (token) headers.Authorization = `Bearer ${token}`
  if (body !== undefined) headers['Content-Type'] = 'application/json'

  let response: Response
  try {
    response = await fetch(`/api${path}`, { method, headers, body: body ? JSON.stringify(body) : undefined, signal })
  } catch {
    throw new ApiError("Can't reach Twiggy. Check your internet connection and try again.", 0)
  }
  if (!response.ok) throw new ApiError(await reason(response), response.status)
  return response
}

export async function send<Reply>(method: string, path: string, body?: unknown): Promise<Reply> {
  const response = await request(method, path, body)
  return response.status === 204 ? (undefined as Reply) : response.json()
}

async function reason(response: Response): Promise<string> {
  const detail = await response.json().then((reply) => reply.detail, () => null)
  if (typeof detail === 'string') return detail
  // FastAPI describes wrong input as a list of problems, each with the name of the field.
  if (Array.isArray(detail)) return `Please check: ${detail.map((problem) => problem.loc.at(-1)).join(', ')}.`
  return 'Something went wrong on our side. Please try again.'
}

export const api = {
  request,
  signUp: (email: string, password: string) => send<{ token: string }>('POST', '/auth/signup', { email, password }),
  logIn: (email: string, password: string) => send<{ token: string }>('POST', '/auth/login', { email, password }),
  logOut: () => send<void>('POST', '/auth/logout'),
  // For an AI assistant such as Claude: separate from this browser's own token, so logging out here doesn't affect it.
  newToken: () => send<{ token: string }>('POST', '/auth/tokens'),
  endOtherTokens: () => send<void>('DELETE', '/auth/tokens'),
  // A guest is a new user without an email. Their token works for 30 days, and then they're deleted.
  startAsGuest: ({ diet, allergens, city, budget }: Answers) =>
    send<{ token: string }>('POST', '/eval/token', { diet, allergens, city, budget }),
  profile: () => send<Profile>('GET', '/profile'),
  saveProfile: (answers: Answers) => send<Profile>('PATCH', '/profile', answers),
}

export const messageOf = (error: unknown) =>
  error instanceof ApiError ? error.message : 'Something went wrong. Please try again.'
