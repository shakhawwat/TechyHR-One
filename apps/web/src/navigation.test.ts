import { describe, expect, it } from 'vitest'
import { nav } from './App'

describe('admin navigation',()=>it('exposes live and clearly unavailable administration areas',()=>{
  expect(nav.map(item=>item.to)).toEqual(
    expect.arrayContaining([
      '/',
      '/inbox',
      '/voice/dashboard',
      '/voice/live-calls',
      '/voice/call-history',
      '/voice/agents',
      '/voice/ivr',
      '/voice/handover',
      '/voice/analytics',
      '/ai',
      '/knowledge',
      '/approvals',
      '/organizations',
      '/employees',
      '/hr',
    ]),
  )
}))
