// SPDX-License-Identifier: AGPL-3.0-or-later
import type { Page } from '@playwright/test';

/**
 * Waits for what is moving to finish, so that colours are judged as they end
 * up and not part way through a list's or a dialog's fade. A move cut short, as
 * when the window changes size, has ended too, though its promise fails. One
 * in a result the browser leaves undrawn until it comes near never says that it
 * has ended, and has no colours to judge, so it is not waited for. Nor is
 * one that follows how far something is scrolled, which ends only at its foot.
 */
export async function settled(page: Page) {
  await page.evaluate(() => {
    const drawn = (a: Animation) => (a.effect as KeyframeEffect | null)?.target?.checkVisibility({ contentVisibilityAuto: true }) !== false;
    return Promise.allSettled(document.getAnimations().filter((a) => a.timeline instanceof DocumentTimeline && a.effect?.getComputedTiming().iterations !== Infinity && drawn(a)).map((a) => a.finished));
  });
}
