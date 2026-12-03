export type UploadDuplicate = {
  take_id: number
  filename: string
  duplicate_of: number | null
}

export function UploadReview({
  items,
  busy,
  onDelete,
  onKeep,
  onDeleteAll,
}: {
  items: UploadDuplicate[]
  busy: boolean
  onDelete: (takeId: number) => void
  onKeep: (takeId: number) => void
  onDeleteAll: () => void
}) {
  if (items.length === 0) return null
  return (
    <section className="panel" aria-label="Upload review">
      <div className="row between">
        <h2>Upload review — {items.length} byte-identical cop{items.length === 1 ? 'y' : 'ies'}</h2>
        <button type="button" disabled={busy} onClick={onDeleteAll}>Delete all remaining</button>
      </div>
      <p className="mono">Each file was kept as its own recording. Choose which copies to remove; originals are protected.</p>
      <table>
        <thead><tr><th>Filename</th><th>New recording</th><th>Matches</th><th>Decision</th></tr></thead>
        <tbody>
          {items.map(item => (
            <tr key={item.take_id}>
              <td>{item.filename}</td>
              <td className="mono">#{item.take_id}</td>
              <td className="mono">#{item.duplicate_of ?? '—'}</td>
              <td className="row">
                <button type="button" disabled={busy} onClick={() => onKeep(item.take_id)}>Keep</button>
                <button type="button" disabled={busy} onClick={() => onDelete(item.take_id)}>Delete copy</button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  )
}
