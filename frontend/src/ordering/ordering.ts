// The cart and orders, straight from the API: pressing + or Cancel needs no AI. All the rules are in the backend.
import { api, send } from '../api'
import { events } from '../events'

export type CartLine = { dish_id: string; name: string; quantity: number; line_total: number; blocked_because: string[] }

export type Cart = { restaurant_name: string | null; items: CartLine[]; total: number }

export type Order = {
  order_id: string
  status: string
  can_cancel: boolean
  restaurant_name: string
  items: { dish_id: string; name: string; quantity: number }[]
  total: number
  placed_at: string
  history: { status: string; at: string }[] // the steps reached so far
}

export const isActive = (order: Order) => order.status !== 'DELIVERED' && order.status !== 'CANCELLED'

export const ordering = {
  cart: () => send<Cart>('GET', '/cart'),
  setQuantity: (dishId: string, quantity: number) => send<Cart>('PATCH', `/cart/items/${dishId}`, { quantity }),
  latestOrder: async () => (await send<Order[]>('GET', '/orders')).at(0) ?? null,
  cancel: (orderId: string) => send<Order>('POST', `/orders/${orderId}/cancel`),
}

/** Calls onChange at each new step, until the order is finished or the connection breaks. */
export async function follow(orderId: string, onChange: (order: Order) => void, signal: AbortSignal) {
  const response = await api.request('GET', `/orders/${orderId}/live`, undefined, signal)
  for await (const { data } of events(response.body!)) onChange(data)
}
