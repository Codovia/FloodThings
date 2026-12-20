import React, { useId, useMemo, useState } from 'react'
import { KARNATAKA_DISTRICTS, DISTRICT_BY_ID } from './karnatakaDistricts.js'
import { STRINGS } from './strings.js'

export default function DistrictChooser({ onChooseDistrict, onLocate = null, locating = false, suggestedDistrictId = '' }) {
  const uid = useId()
  const [query, setQuery] = useState('')
  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    return q ? KARNATAKA_DISTRICTS.filter(d => d.name.toLowerCase().includes(q)) : KARNATAKA_DISTRICTS
  }, [query])
  const suggested = suggestedDistrictId ? DISTRICT_BY_ID.get(suggestedDistrictId) : null

  return (
    <div className="district-chooser" role="region" aria-label={STRINGS.home.chooseDistrictHeading}>
      <div className="district-chooser-controls">
        <label htmlFor={`${uid}-search`} className="visually-hidden">{STRINGS.home.searchDistrictLabel}</label>
        <input
          id={`${uid}-search`}
          type="search"
          value={query}
          maxLength={60}
          onChange={e => setQuery(e.target.value)}
          placeholder={STRINGS.home.searchDistrictPlaceholder}
          aria-label={STRINGS.home.searchDistrictLabel}
        />
        <label htmlFor={`${uid}-select`} className="visually-hidden">{STRINGS.home.selectDistrictLabel}</label>
        <select
          id={`${uid}-select`}
          aria-label={STRINGS.home.selectDistrictLabel}
          value={suggested?.id || ''}
          onChange={e => {
            const picked = DISTRICT_BY_ID.get(e.target.value)
            if (picked) onChooseDistrict(picked)
          }}
        >
          <option value="">{STRINGS.home.selectDistrictOption}</option>
          {filtered.map(d => <option key={d.id} value={d.id}>{d.name}</option>)}
        </select>
        {onLocate && (
          <button type="button" className="secondary locate-button" onClick={onLocate} disabled={locating} aria-busy={locating}>
            {locating ? STRINGS.home.locating : STRINGS.home.useMyLocation}
          </button>
        )}
      </div>
      {query.trim() && filtered.length > 0 && (
        <ul className="district-chooser-matches" aria-label="Matching Karnataka districts">
          {filtered.slice(0, 6).map(d => (
            <li key={d.id}>
              <button type="button" className="secondary" onClick={() => onChooseDistrict(d)}>{d.name}</button>
            </li>
          ))}
        </ul>
      )}
      {query.trim() && filtered.length === 0 && <p role="status" className="muted">{STRINGS.home.noDistrictMatches}</p>}
      {suggested && <p className="muted">{STRINGS.home.suggestedDistrictNote} <strong>{suggested.name}</strong></p>}
    </div>
  )
}
