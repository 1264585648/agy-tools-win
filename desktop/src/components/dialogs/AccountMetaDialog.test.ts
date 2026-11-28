import { describe, expect, it } from 'vitest';
import { parseTags } from './AccountMetaDialog';

describe('parseTags', () => {
  it('splits on commas of either width and keeps spaces inside a tag', () => {
    expect(parseTags('主力, Google AI Pro，备用、 测试  号 ,,主力')).toEqual(['主力', 'Google AI Pro', '备用', '测试 号']);
  });

  it('reads nothing from blank text', () => {
    expect(parseTags('  ,  ')).toEqual([]);
  });
});
