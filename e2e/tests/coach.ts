// The demo coach of the test data (db/seed/test_data.sql) and where the
// setup project keeps its session cookie. Test data only, never real accounts.
import { tmpdir } from 'node:os';
import { join } from 'node:path';

export const COACH_EMAIL = 'laura@kinetune.test';
export const COACH_PASSWORD = 'Test-Only-2026!';
/** in the temp folder, not in reports/: the reports are a CI artifact */
export const STORAGE_STATE = join(tmpdir(), 'kinetune-e2e-coach.json');
