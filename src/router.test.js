import { describe, expect, it } from 'vitest'
import { isOwner, safeRedirect } from './router.js'

describe('route authorization helpers',()=>{
  it('accepts only trusted app metadata for owner access',()=>{
    expect(isOwner({app_metadata:{role:'owner'}})).toBe(true)
    expect(isOwner({user_metadata:{role:'owner'}})).toBe(false)
  })
  it('rejects external and malformed redirects',()=>{
    expect(safeRedirect('/quant/stocks/600036')).toBe('/quant/stocks/600036')
    expect(safeRedirect('//evil.example')).toBe('/')
    expect(safeRedirect('https://evil.example')).toBe('/')
  })
})
