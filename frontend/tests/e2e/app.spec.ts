/** Browser tests with simulated API and tile responses. */
import { AxeBuilder } from '@axe-core/playwright'
import { expect, type Page, test } from '@playwright/test'
import type { SearchResponse } from '../../src/types/api'
import { business, candidate, searchResponse } from '../fixtures'

const TILE = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==',
  'base64',
)
const RESULTS = [
  business(1, {
    name: 'A Pharmacy With an Exceptionally Long Name That Must Wrap Neatly on Small Screens',
    address: '8-2-112/120 Road Number Two, Banjara Hills, Hyderabad, 500033',
    phone: '+91 40 1234 5678',
    website: 'https://care.example.com/',
    opening_hours: 'Mo-Fr 09:00-13:00,14:00-21:00; Sa 10:00-18:00; Su off',
  }),
  business(2, { category: { key: 'clinics', label: 'Clinics and doctors' } }),
  ...[3, 4, 5, 6, 7, 8].map((id) => business(id)),
]

async function mock(page: Page, reply: Partial<SearchResponse> | number = {}) {
  await page.route('https://tile.openstreetmap.org/**', (route) =>
    route.fulfill({ contentType: 'image/png', body: TILE }),
  )
  await page.route('**/api/locations?**', (route) =>
    route.fulfill({
      json: {
        results: [
          { ...candidate(0, 'Hyderabad', 'Telangana, India'), latitude: 17.4156, longitude: 78.4347 },
          candidate(5, 'Hyderabad', 'Sindh, Pakistan'),
        ],
      },
    }),
  )
  await page.route('**/api/search', (route) =>
    typeof reply === 'number'
      ? route.fulfill({
          status: reply,
          json: { error: { code: 'provider_busy', message: 'The service is busy.', retry_after: 1 } },
        })
      : route.fulfill({ json: searchResponse(RESULTS, reply) }),
  )
}

async function searchHyderabad(page: Page) {
  await page.goto('/')
  await page.getByLabel('What are you looking for?').fill('Pharmacies near me')
  await page.getByLabel('Location', { exact: true }).fill('Hyderabad')
  await page.getByRole('button', { name: 'Search', exact: true }).click()
  await page.getByRole('dialog').getByRole('button', { name: /Telangana/ }).click()
  await expect(page.getByRole('article')).toHaveCount(RESULTS.length)
}

async function expectSoundLayout(page: Page) {
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  )
  expect(overflow, 'horizontal overflow').toBeLessThanOrEqual(0)
  const { violations } = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa'])
    .analyze()
  expect(violations.map(({ id, nodes }) => [id, nodes[0]?.html])).toEqual([])
}

for (const [width, height] of [
  [1440, 900],
  [1280, 800],
  [1024, 768],
  [768, 1024],
  [390, 844],
  [360, 740],
] as const) {
  test.describe(`${width}px`, () => {
    test.use({ viewport: { width, height } })

    test('starts accessible and within the screen', async ({ page }) => {
      await mock(page)
      await page.goto('/')
      await expect(page.getByText('Where are you looking?')).toBeVisible()
      await expectSoundLayout(page)
    })

    test('shows accessible results and map within the screen', async ({ page }) => {
      await mock(page)
      await searchHyderabad(page)
      await expectSoundLayout(page)
      const map = page.getByRole('region', { name: 'Map of results' })
      if (width < 768) {
        await expect(map).toBeHidden()
        await page.getByRole('button', { name: 'Map', exact: true }).click()
        await expect(page.getByRole('article')).toHaveCount(0)
      }
      await expect(map).toBeVisible()
      await expect(map.getByRole('link', { name: 'OpenStreetMap' })).toBeInViewport()
      await expectSoundLayout(page)
    })

    test('shows a business on the map', async ({ page }) => {
      await mock(page)
      await searchHyderabad(page)
      await page.getByRole('button', { name: 'View Test Place 3 on the map' }).click()
      const popup = page.locator('.leaflet-popup')
      await expect(popup).toContainText('Test Place 3')
      await expect(popup).toBeInViewport({ ratio: 1 })
      await expect(popup.getByRole('link', { name: 'Original listing' })).toHaveAttribute(
        'href',
        'https://www.openstreetmap.org/node/3',
      )
      if (width < 768) await page.getByRole('button', { name: 'List', exact: true }).click()
      const card = page.getByRole('article', { name: 'Test Place 3' })
      await expect(card.getByRole('button', { name: 'Test Place 3', exact: true })).toHaveAttribute(
        'aria-pressed',
        'true',
      )
    })
  })
}

test('moving the map never searches again, and markers select cards', async ({ page }) => {
  await mock(page)
  let searches = 0
  page.on('request', (request) => {
    if (request.url().endsWith('/api/search') && request.method() === 'POST') searches += 1
  })
  await searchHyderabad(page)
  await page.getByTitle('Test Place 8').click()
  const card = page.getByRole('article', { name: 'Test Place 8' })
  await expect(card).toBeInViewport()
  await expect(card.getByRole('button', { name: 'Test Place 8', exact: true })).toHaveAttribute(
    'aria-pressed',
    'true',
  )
  const box = await page.getByRole('region', { name: 'Map of results' }).boundingBox()
  if (!box) throw new Error('The map has no size.')
  await page.mouse.move(box.x + 60, box.y + box.height - 80)
  await page.mouse.down()
  await page.mouse.move(box.x + 200, box.y + box.height - 160, { steps: 5 })
  await page.mouse.up()
  await page.getByRole('button', { name: 'Zoom in' }).click()
  await page.waitForTimeout(400)
  expect(searches).toBe(1)
})

test('works with the keyboard alone', async ({ page }) => {
  await mock(page)
  await page.goto('/')
  await page.getByLabel('What are you looking for?').focus()
  await page.keyboard.type('pharmacies')
  await page.keyboard.press('Tab')
  await page.keyboard.type('Hyderabad')
  await page.keyboard.press('Enter')
  const dialog = page.getByRole('dialog')
  await expect(dialog).toBeVisible()
  await expectSoundLayout(page)
  await page.keyboard.press('Escape')
  await expect(dialog).toBeHidden()
  await page.getByLabel('Location', { exact: true }).press('Enter')
  await expect(dialog).toBeVisible()
  await page.keyboard.press('Tab')
  await page.keyboard.press('Enter')
  await expect(page.getByRole('article')).toHaveCount(RESULTS.length)
})

test('explains a busy provider and recovers on retry', async ({ page }) => {
  await mock(page, 503)
  await page.goto('/')
  await page.getByRole('button', { name: 'Cafes' }).click()
  await expect(page.getByRole('heading', { name: /service is busy/ })).toBeVisible()
  await expectSoundLayout(page)
  await page.unroute('**/api/search')
  await mock(page)
  await page.getByRole('button', { name: 'Try again', exact: true }).click()
  await expect(page.getByRole('article')).toHaveCount(RESULTS.length)
})

test('respects the wait when a visitor searches too often', async ({ page }) => {
  await mock(page)
  await page.unroute('**/api/search')
  let searches = 0
  await page.route('**/api/search', (route) => {
    searches += 1
    return searches > 1
      ? route.fulfill({ json: searchResponse(RESULTS) })
      : route.fulfill({
          status: 429,
          headers: { 'Retry-After': '3' },
          json: {
            error: { code: 'visitor_rate_limited', message: 'Wait a moment.', retry_after: 3 },
          },
        })
  })
  await page.goto('/')
  await page.getByRole('button', { name: 'Cafes' }).click()
  await expect(page.getByRole('button', { name: /Try again in \d s/ })).toBeDisabled()
  await expectSoundLayout(page)
  await page.getByRole('button', { name: 'Try again', exact: true }).click()
  await expect(page.getByRole('article')).toHaveCount(RESULTS.length)
  expect(searches).toBe(2)
})

test('explains blocked location access', async ({ page }) => {
  // Browser contexts deny permissions that are not granted.
  await page.goto('/')
  await page.getByRole('button', { name: 'Use my location' }).click()
  await expect(page.getByText(/Location access is blocked/)).toBeVisible()
  await expectSoundLayout(page)
})

test.describe('with location access', () => {
  test.use({ permissions: ['geolocation'], geolocation: { latitude: 17.4156, longitude: 78.4347 } })

  test('searches near the device', async ({ page }) => {
    await mock(page)
    await page.goto('/')
    await page.getByRole('button', { name: 'Use my location' }).click()
    await expect(page.getByText('Ready to search near Your location')).toBeVisible()
    const request = page.waitForRequest('**/api/search')
    await page.getByRole('button', { name: 'Pharmacies' }).click()
    expect((await request).postDataJSON()).toMatchObject({ latitude: 17.4156, longitude: 78.4347 })
  })
})
