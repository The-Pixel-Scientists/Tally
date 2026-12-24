// SPDX-License-Identifier: AGPL-3.0-or-later
import type { Page } from '@playwright/test';

/**
 * Waits for what is moving to finish, so that colours are judged as they end
 * up and not part way through a list's or a dialog's fade. A move cut short, as
 * when the window changes size, has ended too, though its promise fails.
 */
export async function settled(page: Page) {
  await page.evaluate(() => Promise.allSettled(document.getAnimations().filter((a) => a.effect?.getComputedTiming().iterations !== Infinity).map((a) => a.finished)));
}
