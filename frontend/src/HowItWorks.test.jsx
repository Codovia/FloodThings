import React from 'react'
import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import HowItWorks from './HowItWorks.jsx'

afterEach(cleanup)

it('lists all four Karnataka rainfall zones with their rainfall ranges and IMD separation note', () => {
  render(<HowItWorks navigate={vi.fn()} />)
  fireEvent.click(screen.getByRole('tab', { name: 'Rainfall zones' }))
  expect(screen.getByRole('heading', { name: 'Four rainfall zones across Karnataka' })).toBeTruthy()
  const text = document.body.textContent || ''
  for (const label of ['Coastal', 'Malnad / Western Ghats', 'North Interior', 'South Maidan']) {
    expect(text).toContain(label)
  }
  for (const range of ['3,000–4,000 mm', '1,500–3,000 mm', '500–700 mm', '700–900 mm']) {
    expect(text).toContain(range)
  }
  expect(text).toMatch(/Official IMD rainfall categories/i)
  expect(text).toMatch(/separate IMD-attributed display layer/i)
  expect(text).toContain('flood_grid_v2')
  expect(screen.getByRole('link', { name: /FLOOD_METHOD\.md/i }).getAttribute('href')).toBe('/FLOOD_METHOD.md')
})
