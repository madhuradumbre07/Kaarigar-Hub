import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import ProductDetails from './ProductDetails';

const authenticatedFetchMock = vi.fn();

vi.mock('../context/AuthContext', () => ({
  useAuth: () => ({
    profile: { id: 12, role: 'BUYER', username: 'buyer' },
    authLoading: false,
    addToCart: vi.fn(),
  }),
}));

vi.mock('../api/auth', () => ({
  authenticatedFetch: (...args) => authenticatedFetchMock(...args),
  readApiError: vi.fn().mockResolvedValue('Request failed'),
}));

describe('ProductDetails customization', () => {
  beforeEach(() => {
    authenticatedFetchMock.mockReset();
  });

  it('submits a customization through the custom-request API', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => {
      const path = String(url);
      if (path.includes('/api/products/42/')) {
        return {
          ok: true,
          json: async () => ({
            id: 42,
            name: 'Blue Mug',
            description: 'Handmade mug',
            price: '500.00',
            stock: 3,
            category: 1,
            artisan: 7,
            image: null,
          }),
        };
      }
      if (path.includes('/api/products/categories/')) {
        return {
          ok: true,
          json: async () => [{ id: 1, name: 'Pottery' }],
        };
      }
      if (path.includes('/api/users/artisans/')) {
        return {
          ok: true,
          json: async () => [{
            id: 7,
            username: 'artisan',
            store_name: 'Clay Studio',
            location: 'Pune',
            craft_specialisation: 'Ceramics',
            bio: 'Handmade pottery',
            profile_photo: null,
          }],
        };
      }
      if (path.includes('/api/products/')) {
        return {
          ok: true,
          json: async () => ({ results: [] }),
        };
      }
      throw new Error(`Unexpected URL: ${path}`);
    });

    authenticatedFetchMock.mockResolvedValue({
      ok: true,
      json: async () => ({ id: 99 }),
    });

    render(
      <MemoryRouter initialEntries={['/products/42']}>
        <Routes>
          <Route path="/products/:id" element={<ProductDetails />} />
        </Routes>
      </MemoryRouter>,
    );

    await screen.findByRole('heading', { name: 'Blue Mug' });
    fireEvent.click(screen.getByRole('button', { name: 'Request Customization' }));
    fireEvent.change(screen.getByPlaceholderText('Enter your name'), {
      target: { value: 'Buyer Name' },
    });
    fireEvent.change(screen.getByPlaceholderText(/Tell the artisan/), {
      target: { value: 'Please use a cobalt glaze.' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Send Enquiry' }));

    await waitFor(() => {
      expect(authenticatedFetchMock).toHaveBeenCalledWith(
        '/api/users/custom-requests/',
        expect.objectContaining({ method: 'POST' }),
      );
    });
  });
});
