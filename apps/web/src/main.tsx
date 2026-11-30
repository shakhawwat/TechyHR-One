import React from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import App from './App'
import { AuthProvider } from './lib/auth'
import './index.css'

const queryClient=new QueryClient({defaultOptions:{queries:{retry:(count,error)=>!(error instanceof Error&&'status'in error&&(error as {status:number}).status===403)&&count<2,staleTime:5000}}})
ReactDOM.createRoot(document.getElementById('root')!).render(<React.StrictMode><BrowserRouter><QueryClientProvider client={queryClient}><AuthProvider><App/></AuthProvider></QueryClientProvider></BrowserRouter></React.StrictMode>)
