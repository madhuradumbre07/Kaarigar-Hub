import { describe, expect, it } from 'vitest';
import { apiUrl, resolveMediaUrl } from './config';

describe('API configuration', () => {
  it('uses relative same-origin API paths by default', () => {
    expect(apiUrl('/api/users/profile/')).toMatch(/\/api\/users\/profile\/$/);
  });

  it('keeps absolute provider media URLs unchanged', () => {
    expect(resolveMediaUrl('https://example.com/image.webp')).toBe(
      'https://example.com/image.webp',
    );
  });
});
