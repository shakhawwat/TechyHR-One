import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, configureApiAuth, request } from './api'

describe('API client',()=>{
  afterEach(()=>vi.restoreAllMocks())
  it('adds the in-memory access token and parses data',async()=>{
    configureApiAuth(()=> 'private-test-token')
    const fetcher=vi.spyOn(globalThis,'fetch').mockResolvedValue(new Response(JSON.stringify({status:'ready'}),{status:200,headers:{'Content-Type':'application/json'}}))
    await expect(request('/api/v1/ready')).resolves.toEqual({status:'ready'})
    expect(fetcher.mock.calls[0][1]?.headers).toMatchObject({Authorization:'Bearer private-test-token'})
  })
  it('surfaces backend rejection without simulated success',async()=>{
    vi.spyOn(globalThis,'fetch').mockResolvedValue(new Response(JSON.stringify({detail:'Tenant administrator required'}),{status:403,headers:{'Content-Type':'application/json'}}))
    await expect(request('/api/denied')).rejects.toEqual(expect.objectContaining({status:403,message:'Tenant administrator required'}))
  })
})
