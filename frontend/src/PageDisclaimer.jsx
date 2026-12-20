import React from 'react'
import { PageLink } from './AppNavigation.jsx'
import { STRINGS } from './strings.js'

export default function PageDisclaimer({ navigate }) {
  return (
    <footer className="app-footer" data-testid="page-disclaimer">
      <p>
        <strong>FloodPulse</strong> · {STRINGS.disclaimer.dataPrefix}{' '}
        <a href="https://open-meteo.com/">{STRINGS.disclaimer.dataSource}</a> (
        <a href="https://creativecommons.org/licenses/by/4.0/">{STRINGS.disclaimer.dataLicence}</a>) ·{' '}
        <span>{STRINGS.disclaimer.page}</span> ·{' '}
        <PageLink to="/privacy" navigate={navigate}>{STRINGS.disclaimer.privacyLink}</PageLink>
      </p>
    </footer>
  )
}
