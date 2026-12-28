// SPDX-License-Identifier: AGPL-3.0-or-later

/** Keep the figures that pop up over a chart inside the room it has. Plot puts
 * them to one side of the bar or the point, and where neither side is wide
 * enough they run over the edge, cut off half way through a number. One moved
 * back in loses its arrow, which would point at the wrong bar. */
export function keepTipsIn(svg: Element, within: Element): () => void {
  const put = () => {
    const room = within.getBoundingClientRect();
    for (const tip of svg.querySelectorAll<SVGGElement>('g[aria-label="tip"] > g')) {
      const path = tip.querySelector('path');
      const text = tip.querySelector('text');
      if (!path || !text) continue;
      const box = path.getBoundingClientRect();
      const over = box.left < room.left ? room.left - box.left : box.right > room.right ? Math.max(room.right - box.right, room.left - box.left) : 0;
      if (Math.abs(over) < 1) continue;
      const scale = tip.ownerSVGElement?.getScreenCTM()?.a || 1;
      tip.setAttribute('transform', `${tip.getAttribute('transform') ?? ''} translate(${(over / scale).toFixed(1)},0)`.trim());
      const words = text.getBBox();
      const [, x = 0, y = 0] = (/translate\(\s*(-?[\d.]+)[\s,]+(-?[\d.]+)/.exec(text.getAttribute('transform') ?? '') ?? []).map(Number);
      path.setAttribute('d', `M${words.x + x - 8},${words.y + y - 8}h${words.width + 16}v${words.height + 16}h${-words.width - 16}z`);
    }
  };
  // Plot draws them afresh for each move of the pointer, and settles their shape a moment later.
  const watch = new MutationObserver(put);
  watch.observe(svg, { childList: true, subtree: true, attributeFilter: ['d'] });
  return () => watch.disconnect();
}
