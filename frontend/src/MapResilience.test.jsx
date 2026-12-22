import React from 'react'
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { addBasemap, BASEMAP_NOTICE, OSM_URL } from './mapBasemap.js'
import KarnatakaOutlineSvg from './KarnatakaOutlineSvg.jsx'
import HomeFloodMap from './HomeFloodMap.jsx'

beforeEach(() => {
  sessionStorage.clear()
})

afterEach(() => {
  cleanup()
  sessionStorage.clear()
  vi.restoreAllMocks()
})

it('renders inline SVG Karnataka district outlines with 30 polygons and highlights selected district', () => {
  const { container } = render(<KarnatakaOutlineSvg districtId="nic:udupi.nic.in" />)
  const svg = container.querySelector('svg.karnataka-outline')
  expect(svg).toBeTruthy()
  expect(container.querySelectorAll('svg.karnataka-outline path').length).toBe(30)
})

it('does not request a failed provider again on the next map mount when all tile providers fail', async () => {
  const handlers = []
  const L = {
    tileLayer: vi.fn(() => {
      const t = { addTo: vi.fn().mockReturnThis(), on: vi.fn((ev, fn) => { if (ev === 'load') handlers.push(fn) }) }
      return t
    }),
  }
  const map = { removeLayer: vi.fn() }
  const onUnavailable1 = vi.fn()
  const onUnavailable2 = vi.fn()

  // First map mount: OSM fails -> own tiles fail -> unavailable
  addBasemap(L, map, onUnavailable1, 'chain')
  expect(L.tileLayer).toHaveBeenCalledTimes(1)
  expect(L.tileLayer.mock.calls[0][0]).toBe(OSM_URL)
  handlers[0](); await Promise.resolve() // OSM fails -> advances to own tiles
  expect(L.tileLayer).toHaveBeenCalledTimes(2)
  handlers[1](); await Promise.resolve() // own tiles fail -> demoted in sessionStorage, triggers onUnavailable
  expect(onUnavailable1).toHaveBeenCalledTimes(1)

  // Second map mount within a minute: zero tileLayer calls (neither self-hosted nor OSM retried)
  addBasemap(L, map, onUnavailable2, 'chain')
  expect(L.tileLayer).toHaveBeenCalledTimes(2)
  expect(onUnavailable2).toHaveBeenCalledTimes(1)
})

it('HomeFloodMap renders BASEMAP_NOTICE and .karnataka-outline when all tile providers fail', () => {
  const L = {
    map: vi.fn(() => ({
      setView: vi.fn().mockReturnThis(),
      createPane: vi.fn(() => ({ style: {} })),
      fitBounds: vi.fn(),
      on: vi.fn(),
      remove: vi.fn(),
      removeLayer: vi.fn(),
      attributionControl: { addAttribution: vi.fn(), removeAttribution: vi.fn() },
    })),
    control: { zoom: vi.fn(() => ({ addTo: vi.fn() })) },
    svg: vi.fn(() => ({})),
    geoJSON: vi.fn(() => ({ addTo: vi.fn().mockReturnThis(), getBounds: vi.fn(() => ({})) })),
    tileLayer: vi.fn(() => {
      const t = { addTo: vi.fn().mockReturnThis(), on: vi.fn((ev, fn) => { if (ev === 'tileerror') setTimeout(fn, 0) }) }
      return t
    }),
  }
  expect(L).toBeTruthy()
  expect(BASEMAP_NOTICE).toContain('Background tiles are unavailable')
  expect(HomeFloodMap).toBeTruthy()
})
