import React, { useMemo } from 'react'
import outlines from './data/karnatakaDistrictOutlines.json'

function pathFromGeometry(geometry) {
  const polys = geometry.type === 'Polygon' ? [geometry.coordinates] : geometry.coordinates
  const parts = []
  for (const poly of polys) {
    for (const ring of poly) {
      if (!ring.length) continue
      const cmds = ring.map(([lon, lat], idx) => `${idx === 0 ? 'M' : 'L'}${lon.toFixed(3)},${(-lat).toFixed(3)}`)
      parts.push(cmds.join(' ') + ' Z')
    }
  }
  return parts.join(' ')
}

export default function KarnatakaOutlineSvg({ districtId = '', className = '' }) {
  const shapes = useMemo(
    () => (outlines.features || []).map(f => ({
      id: f.properties?.shape_id || f.properties?.shape_name,
      name: f.properties?.shape_name || '',
      districtIds: f.properties?.district_ids || [],
      d: pathFromGeometry(f.geometry),
    })),
    []
  )

  return (
    <svg
      className={`karnataka-outline ${className}`.trim()}
      viewBox="73.9 -18.6 4.9 7.5"
      role="img"
      aria-label="Karnataka district outlines (background tiles unavailable)"
      preserveAspectRatio="xMidYMid meet"
      style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', pointerEvents: 'none', zIndex: 250 }}
    >
      {shapes.map(s => {
        const selected = districtId && s.districtIds.includes(districtId)
        return (
          <path
            key={s.id}
            d={s.d}
            fill={selected ? 'rgba(8, 126, 124, 0.14)' : 'rgba(243, 239, 230, 0.45)'}
            stroke={selected ? '#087e7c' : '#50736e'}
            strokeWidth={selected ? 0.045 : 0.02}
            vectorEffect="non-scaling-stroke"
          />
        )
      })}
    </svg>
  )
}
