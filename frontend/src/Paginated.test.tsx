import { describe, expect, it } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { Paginated } from './Paginated'

const items = Array.from({ length: 25 }, (_, i) => `item-${i + 1}`)

describe('Paginated', () => {
  it('defaults to 10 rows and pages through all items', () => {
    const { unmount } = render(
      <Paginated items={items} label="Things">
        {pageItems => <ul>{pageItems.map(item => <li key={item}>{item}</li>)}</ul>}
      </Paginated>
    )

    expect(screen.getByText('item-1')).toBeTruthy()
    expect(screen.getByText('item-10')).toBeTruthy()
    expect(screen.queryByText('item-11')).toBeNull()
    expect(screen.getByText('Page 1 / 3')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Next' }))
    expect(screen.getByText('item-11')).toBeTruthy()
    expect(screen.getByText('Page 2 / 3')).toBeTruthy()
    unmount()
    cleanup()
  })

  it('offers 10, 50 and 100 rows and resets to page 1 when changed', () => {
    render(
      <Paginated items={items} label="Things">
        {pageItems => <ul>{pageItems.map(item => <li key={item}>{item}</li>)}</ul>}
      </Paginated>
    )

    const select = screen.getByLabelText('Things rows per page') as HTMLSelectElement
    expect([...select.options].map(o => o.value)).toEqual(['10', '50', '100'])

    fireEvent.click(screen.getByRole('button', { name: 'Last' }))
    expect(screen.getByText('Page 3 / 3')).toBeTruthy()

    fireEvent.change(select, { target: { value: '50' } })
    expect(screen.getByText('item-25')).toBeTruthy()
    expect(screen.getByText('Page 1 / 1')).toBeTruthy()
    cleanup()
  })
})
