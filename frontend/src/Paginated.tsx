import { useEffect, useState, type ReactNode } from 'react'

export const PAGE_SIZES = [10, 50, 100]

export function Paginated<T>({
  items,
  label,
  children,
}: {
  items: T[]
  label: string
  children: (pageItems: T[]) => ReactNode
}) {
  const [pageSize, setPageSize] = useState(10)
  const [page, setPage] = useState(1)
  const pages = Math.max(1, Math.ceil(items.length / pageSize))

  useEffect(() => {
    if (page > pages) setPage(pages)
  }, [page, pages])

  const start = (page - 1) * pageSize
  const pageItems = items.slice(start, start + pageSize)

  return (
    <>
      {children(pageItems)}
      {items.length > 0 && (
        <div className="pagination" aria-label={`${label} pagination`}>
          <span className="mono">{items.length} items</span>
          <label>
            Rows
            <select
              aria-label={`${label} rows per page`}
              value={pageSize}
              onChange={e => {
                setPageSize(Number(e.target.value))
                setPage(1)
              }}
            >
              {PAGE_SIZES.map(size => <option key={size} value={size}>{size}</option>)}
            </select>
          </label>
          <button type="button" disabled={page === 1} onClick={() => setPage(1)}>First</button>
          <button type="button" disabled={page === 1} onClick={() => setPage(p => p - 1)}>Prev</button>
          <span className="mono">Page {page} / {pages}</span>
          <button type="button" disabled={page === pages} onClick={() => setPage(p => p + 1)}>Next</button>
          <button type="button" disabled={page === pages} onClick={() => setPage(pages)}>Last</button>
        </div>
      )}
    </>
  )
}
