// Pager: previous / next buttons for paginated admin lists.

interface Props {
  total: number
  limit: number
  offset: number
  onChange: (offset: number) => void
}

export default function Pager({ total, limit, offset, onChange }: Props) {
  const first = total === 0 ? 0 : offset + 1
  const last = Math.min(offset + limit, total)
  return (
    <div className="form-actions">
      <span className="muted">
        {first}–{last} of {total}
      </span>
      <button className="btn btn-sm btn-secondary" disabled={offset === 0} onClick={() => onChange(Math.max(0, offset - limit))}>
        ← Previous
      </button>
      <button className="btn btn-sm btn-secondary" disabled={offset + limit >= total} onClick={() => onChange(offset + limit)}>
        Next →
      </button>
    </div>
  )
}
