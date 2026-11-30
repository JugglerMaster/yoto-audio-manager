import { describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { UploadReview, type UploadDuplicate } from './UploadReview'

const items: UploadDuplicate[] = [
  { take_id: 10, filename: 'clip 2.m4a', duplicate_of: 5 },
  { take_id: 11, filename: 'other.m4a', duplicate_of: 6 },
]

describe('UploadReview', () => {
  it('lists duplicates and lets the user keep or delete each one', () => {
    const onDelete = vi.fn()
    const onKeep = vi.fn()
    const { unmount } = render(
      <UploadReview items={items} busy={false} onDelete={onDelete} onKeep={onKeep} onDeleteAll={vi.fn()} />
    )
    expect(screen.getByText('clip 2.m4a')).toBeTruthy()
    expect(screen.getAllByRole('button', { name: 'Delete copy' })).toHaveLength(2)

    fireEvent.click(screen.getAllByRole('button', { name: 'Keep' })[0])
    expect(onKeep).toHaveBeenCalledWith(10)

    fireEvent.click(screen.getAllByRole('button', { name: 'Delete copy' })[1])
    expect(onDelete).toHaveBeenCalledWith(11)
    unmount()
    cleanup()
  })

  it('can delete all remaining copies', () => {
    const onDeleteAll = vi.fn()
    render(<UploadReview items={items} busy={false} onDelete={vi.fn()} onKeep={vi.fn()} onDeleteAll={onDeleteAll} />)
    fireEvent.click(screen.getByRole('button', { name: 'Delete all remaining' }))
    expect(onDeleteAll).toHaveBeenCalled()
    cleanup()
  })
})
