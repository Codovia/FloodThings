import React from 'react'
import { KARNATAKA_DISTRICTS, DISTRICT_BY_ID } from './karnatakaDistricts.js'
import { STRINGS } from './strings.js'

export default function DistrictChooser({ value = '', onChooseDistrict }) {
  return <select className="district-chooser" aria-label={STRINGS.home.selectDistrictLabel} value={value}
    onChange={e => onChooseDistrict(DISTRICT_BY_ID.get(e.target.value) || null)}>
    <option value="">{STRINGS.home.selectDistrictOption}</option>
    {KARNATAKA_DISTRICTS.map(d => <option key={d.id} value={d.id}>{d.name}</option>)}
  </select>
}
