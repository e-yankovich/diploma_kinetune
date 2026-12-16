// Logs the demo coach of the test data in once (POST /api/v1/auth/login) and
// keeps the session cookie for the other tests (playwright.config.ts,
// storageState). The login page itself is tested in login.spec.ts.
import { expect, test as setup } from '@playwright/test';
import { COACH_EMAIL, COACH_PASSWORD, STORAGE_STATE } from './coach';

setup('log in the demo coach', async ({ request }) => {
  const response = await request.post('/api/v1/auth/login', {
    data: { email: COACH_EMAIL, password: COACH_PASSWORD },
  });
  expect(response.status()).toBe(200);
  await request.storageState({ path: STORAGE_STATE });
});
