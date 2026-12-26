// Keeps the cart and the latest order up to date, whoever changes them: the user, Genie or time.
import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError } from '../api'
import { type Cart, follow, isActive, type Order, ordering } from './ordering'

const CONNECT_AGAIN_AFTER = 3000 // milliseconds
const SHOWN_FOR = 60 * 60 * 1000 // an order from yesterday is no news

export function useOrdering(onExpired: () => void) {
  const [cart, setCart] = useState<Cart | null>(null) // null: not loaded yet
  const [order, setOrder] = useState<Order | null>(null)
  const latest = useRef(0)

  /** Called often, so an older reply that arrives late must not replace a newer one. */
  const refresh = useCallback(async () => {
    const turn = ++latest.current
    try {
      const [newCart, newOrder] = await Promise.all([ordering.cart(), ordering.latestOrder()])
      if (turn !== latest.current) return
      setCart(newCart)
      setOrder(newOrder && Date.now() - new Date(newOrder.placed_at).getTime() < SHOWN_FOR ? newOrder : null)
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) onExpired()
      // Otherwise keep what's shown: the chat says it if there's no connection.
    }
  }, [])

  const followed = order && isActive(order) ? order.order_id : null
  useEffect(() => {
    if (!followed) return
    const stop = new AbortController()
    const keepFollowing = async () => {
      while (!stop.signal.aborted) {
        await follow(followed, (newer) => !stop.signal.aborted && setOrder(newer), stop.signal).catch(() => {})
        await new Promise((resolve) => setTimeout(resolve, CONNECT_AGAIN_AFTER))
      }
    }
    keepFollowing()
    return () => stop.abort()
  }, [followed])

  async function setQuantity(dishId: string, quantity: number) {
    const turn = ++latest.current
    const changed = await ordering.setQuantity(dishId, quantity)
    if (turn === latest.current) setCart(changed)
  }

  async function cancel() {
    if (!order) return
    ++latest.current
    setOrder(await ordering.cancel(order.order_id))
  }

  return { cart, order, refresh, setQuantity, cancel }
}
