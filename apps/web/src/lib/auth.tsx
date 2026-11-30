import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { configureApiAuth } from './api'

type Claims = { sub?:string; preferred_username?:string; email?:string; realm_access?:{roles?:string[]}; resource_access?:Record<string,{roles?:string[]}> }
type AuthValue = { authenticated:boolean; loading:boolean; token:string|null; claims:Claims|null; roles:string[]; login:()=>Promise<void>; logout:()=>void }
const AuthContext = createContext<AuthValue|null>(null)
const issuer = import.meta.env.VITE_OIDC_ISSUER || 'http://127.0.0.1:8180/realms/techyhr-dev'
const clientId = import.meta.env.VITE_OIDC_CLIENT_ID || 'techyhr-local-admin'
const redirectUri = `${window.location.origin}/auth/callback`

const random = (size=48) => { const b=new Uint8Array(size); crypto.getRandomValues(b); return Array.from(b,x=>x.toString(16).padStart(2,'0')).join('') }
const b64url = (bytes:ArrayBuffer) => btoa(String.fromCharCode(...new Uint8Array(bytes))).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'')
const decode = (token:string):Claims => JSON.parse(atob(token.split('.')[1].replace(/-/g,'+').replace(/_/g,'/')))

export function AuthProvider({children}:{children:ReactNode}) {
  const [token,setToken] = useState<string|null>(null)
  const [loading,setLoading] = useState(true)
  const claims = useMemo(()=>token ? decode(token) : null,[token])
  const roles = useMemo(()=>[...(claims?.realm_access?.roles||[]),...Object.values(claims?.resource_access||{}).flatMap(x=>x.roles||[])],[claims])

  const login = useCallback(async()=>{
    const verifier=random(64), state=random(24)
    const challenge=b64url(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(verifier)))
    sessionStorage.setItem('oidc_verifier',verifier); sessionStorage.setItem('oidc_state',state)
    const q=new URLSearchParams({response_type:'code',client_id:clientId,redirect_uri:redirectUri,scope:'openid profile email',state,code_challenge:challenge,code_challenge_method:'S256'})
    window.location.assign(`${issuer}/protocol/openid-connect/auth?${q}`)
  },[])

  useEffect(()=>{
    const finish=async()=>{
      if (window.location.pathname !== '/auth/callback') { setLoading(false); return }
      const q=new URLSearchParams(window.location.search), code=q.get('code'), state=q.get('state')
      const verifier=sessionStorage.getItem('oidc_verifier'), expected=sessionStorage.getItem('oidc_state')
      sessionStorage.removeItem('oidc_verifier'); sessionStorage.removeItem('oidc_state')
      if (!code || !verifier || !state || state!==expected) { setLoading(false); return }
      const body=new URLSearchParams({grant_type:'authorization_code',client_id:clientId,redirect_uri:redirectUri,code,code_verifier:verifier})
      const response=await fetch(`${issuer}/protocol/openid-connect/token`,{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body})
      if (response.ok) { const data=await response.json(); setToken(data.access_token); history.replaceState({},'', '/') }
      setLoading(false)
    }
    void finish()
  },[])
  useEffect(()=>configureApiAuth(()=>token),[token])
  const logout=()=>{ setToken(null); window.location.assign(`${issuer}/protocol/openid-connect/logout?${new URLSearchParams({client_id:clientId,post_logout_redirect_uri:window.location.origin})}`) }
  return <AuthContext.Provider value={{authenticated:!!token,loading,token,claims,roles,login,logout}}>{children}</AuthContext.Provider>
}
export const useAuth=()=>{ const x=useContext(AuthContext); if(!x) throw new Error('AuthProvider missing'); return x }
