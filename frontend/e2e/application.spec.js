import { randomUUID } from 'node:crypto';
import { expect, test } from '@playwright/test';

const apiUrl = process.env.PLAYWRIGHT_API_URL;

test('register, browse, place an isolated test order, and view/cancel history', async ({ page }) => {
  const email = `browser-${randomUUID()}@twiggy.test`;
  const password = 'test-password-123';

  await page.goto('/register');
  await page.getByLabel('Full name').fill('Browser Test User');
  await page.getByLabel('Email address').fill(email);
  await page.getByLabel('Password', { exact: true }).fill(password);
  await page.locator('#confirm-password').fill(password);
  await page.getByRole('button', { name: 'Create account' }).click();

  await expect(page.getByRole('heading', { name: 'Set your food profile' })).toBeVisible();
  await page.getByLabel('Your city').fill('Bengaluru');
  await page.getByRole('button', { name: /Let’s explore/ }).click();
  await expect(page).toHaveURL(/\/home$/);

  await page.getByRole('link', { name: /View .* menu/ }).first().click();
  await expect(page.getByRole('heading', { name: 'Explore the menu' })).toBeVisible();
  await page.getByRole('button', { name: 'Add to cart' }).first().click();
  await expect(page.getByText(/added to your cart/)).toBeVisible();

  await page.getByRole('link', { name: /Cart/ }).first().click();
  await expect(page.getByRole('link', { name: /Cart, 1 items/ }).first()).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Your cart' })).toBeVisible();
  await page.getByRole('link', { name: 'Review order' }).click();
  await expect(page.getByRole('heading', { name: 'Order preview' })).toBeVisible();
  await page.getByRole('button', { name: 'Confirm and place order' }).click();
  await expect(page.getByRole('heading', { name: 'Thank you. Your order is in.' })).toBeVisible();

  page.on('dialog', (dialog) => dialog.accept());
  await page.getByRole('button', { name: /View order/ }).click();
  await expect(page.getByRole('heading', { name: 'My orders' })).toBeVisible();
  await expect(page.locator('.order-card')).toHaveCount(1);
  await expect(page.locator('.order-card')).toContainText('Mysore Masala Dosa');
  await page.getByRole('button', { name: 'Cancel order' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'This order was cancelled.' })).toBeVisible();
});

test('login and browser theme preference persist after reload', async ({ page, request }) => {
  const email = `settings-${randomUUID()}@twiggy.test`;
  const password = 'test-password-123';
  const registration = await request.post(`${apiUrl}/api/auth/register`, {
    data: { full_name: 'Settings Test User', email, password },
  });
  expect(registration.status()).toBe(201);
  const { token } = await registration.json();
  const profile = await request.put(`${apiUrl}/api/profile`, {
    headers: { Authorization: `Bearer ${token}` },
    data: {
      diet: 'veg',
      allergens: [],
      city: 'Bengaluru',
      budget: 500,
      delivery_address: { city: 'Bengaluru' },
    },
  });
  expect(profile.status()).toBe(200);

  await page.goto('/login');
  await page.getByLabel('Email address').fill(email);
  await page.getByLabel('Password', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Log in' }).click();
  await expect(page.getByRole('navigation', { name: 'Main navigation' })).toBeVisible();
  await page.getByRole('link', { name: 'Settings', exact: true }).click();
  await page.locator('input[name="theme"][value="dark"]').check();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
  await expect.poll(() => page.evaluate(() => localStorage.getItem('twiggy.settings.v1')))
    .toContain('"theme":"dark"');
  await page.reload();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
});
