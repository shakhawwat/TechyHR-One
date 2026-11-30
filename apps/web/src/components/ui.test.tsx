import { render,screen } from '@testing-library/react'
import { describe,expect,it } from 'vitest'
import { Unavailable } from './ui'

describe('unavailable modules',()=>it('clearly labels missing backend capability',()=>{
  render(<Unavailable module="Payroll"/>)
  expect(screen.getByText('Payroll API unavailable')).toBeInTheDocument()
  expect(screen.getByText(/will not fabricate/i)).toBeInTheDocument()
}))
