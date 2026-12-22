import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import React from 'react'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import DistrictChooser from './DistrictChooser.jsx'
import { KARNATAKA_DISTRICTS } from './karnatakaDistricts.js'
import { readStoredDistrict, writeStoredDistrict } from './districtStorage.js'

afterEach(() => {
  cleanup()
  localStorage.clear()
  document.cookie = 'floodpulse_district=; Path=/; Max-Age=0'
})

describe('Karnataka district list & chooser', () => {
  it('matches all 31 canonical NIC districts in karnataka_location_directory_v2', () => {
    const dir = JSON.parse(readFileSync(resolve(process.cwd(), '../data/reference/karnataka_location_directory_v2/directory.json'), 'utf8'))
    expect(KARNATAKA_DISTRICTS).toHaveLength(31)
    expect(KARNATAKA_DISTRICTS).toEqual(dir.districts.map(d => ({ id: d.id, name: d.name })))
    expect(dir.districts.every(d => d.representative_point === null)).toBe(true)
  })

  it('persists chosen district in localStorage and cookie without coordinates', () => {
    writeStoredDistrict('nic:udupi.nic.in')
    expect(localStorage.getItem('floodpulse_district_id')).toBe('nic:udupi.nic.in')
    expect(document.cookie).toContain('floodpulse_district=nic%3Audupi.nic.in')
    expect(readStoredDistrict()).toEqual({ id: 'nic:udupi.nic.in', name: 'Udupi' })

    localStorage.clear()
    expect(readStoredDistrict()).toEqual({ id: 'nic:udupi.nic.in', name: 'Udupi' })
    writeStoredDistrict('')
    expect(readStoredDistrict()).toBeNull()
  })

  it('shows the current district and reports a new choice or a return to all Karnataka', () => {
    const onChoose = vi.fn()
    render(<DistrictChooser value="nic:udupi.nic.in" onChooseDistrict={onChoose} />)
    const select = screen.getByRole('combobox', { name: 'Choose Karnataka district' })
    expect(select.value).toBe('nic:udupi.nic.in')
    fireEvent.change(select, { target: { value: 'nic:kodagu.nic.in' } })
    expect(onChoose).toHaveBeenLastCalledWith({ id: 'nic:kodagu.nic.in', name: 'Kodagu' })
    fireEvent.change(select, { target: { value: '' } })
    expect(onChoose).toHaveBeenLastCalledWith(null)
  })
})
