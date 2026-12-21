// SPDX-License-Identifier: AGPL-3.0-or-later

import { describe, expect, it } from 'vitest';

import { crc32, makeZip } from './zip.ts';

const text = (s: string) => new TextEncoder().encode(s);

describe('zip archive', () => {
  it('checks contents with the standard CRC-32', () => {
    expect(crc32(text('123456789'))).toBe(0xcbf43926);
    expect(crc32(new Uint8Array())).toBe(0);
  });

  it('lists every entry in the central directory, with UTF-8 names', () => {
    const zip = makeZip([{ name: '01 Bar chart.png', data: text('abc') }, { name: 'Ystadegau ŵ.txt', data: text('hello') }], new Date(2026, 11, 21, 20, 30, 10));
    const view = new DataView(zip.buffer);
    const end = zip.length - 22;
    expect(view.getUint32(end, true)).toBe(0x06054b50);
    expect(view.getUint16(end + 10, true)).toBe(2);
    let at = view.getUint32(end + 16, true);
    const names: string[] = [];
    for (let i = 0; i < 2; i++) {
      expect(view.getUint32(at, true)).toBe(0x02014b50);
      expect(view.getUint16(at + 8, true) & 0x0800).toBe(0x0800);
      const length = view.getUint16(at + 28, true);
      const local = view.getUint32(at + 42, true);
      expect(view.getUint32(local, true)).toBe(0x04034b50);
      names.push(new TextDecoder().decode(zip.subarray(at + 46, at + 46 + length)));
      at += 46 + length;
    }
    expect(names).toEqual(['01 Bar chart.png', 'Ystadegau ŵ.txt']);
    // The first file's bytes follow its local header and name, stored as they are.
    expect(new TextDecoder().decode(zip.subarray(30 + 16, 30 + 16 + 3))).toBe('abc');
  });
});
