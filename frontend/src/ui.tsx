// Small pieces that several pages share.
import type { ComponentProps, ReactNode } from 'react'
import logo from './logo.svg'

export const Logo = () => (
  <span className="flex items-center gap-2.5 font-heading text-xl font-bold">
    <img src={logo} alt="" className="size-7" />
    Twiggy Genie
  </span>
)

export const Button = ({ className = '', ...rest }: ComponentProps<'button'>) => (
  <button
    className={`h-13 rounded-full bg-main px-10 font-bold text-white transition-colors hover:bg-main-dark disabled:cursor-default disabled:opacity-60 ${className}`}
    {...rest}
  />
)

// 16 px text or more: with smaller text, an iPhone zooms in when you tap the box.
export const fieldStyle =
  'h-13 w-full rounded-[14px] border border-field bg-card px-4 text-base placeholder:text-soft/70 focus:outline-2 focus:outline-offset-0 focus:outline-main'

export const Field = ({ label, children }: { label: string; children: ReactNode }) => (
  <label className="block">
    <span className="mb-2 block font-bold">{label}</span>
    {children}
  </label>
)

export const Problem = ({ children }: { children: ReactNode }) => (
  <p role="alert" className="rounded-[14px] bg-warn-light px-4 py-3 text-warn">
    {children}
  </p>
)
