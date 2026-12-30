import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import Login from './Login';

vi.mock('../context/AuthContext', () => ({
  useAuth: () => ({
    login: vi.fn(),
    loginWithGoogle: vi.fn(),
  }),
}));

vi.mock('../components/GoogleAuthButton', () => ({
  default: () => <button type="button">Continue with Google</button>,
}));

vi.mock('../api/auth', () => ({
  ensureCsrfToken: vi.fn().mockResolvedValue('test-csrf'),
  readApiError: vi.fn().mockResolvedValue('Request failed'),
}));

describe('Login', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('submits the password reset request through the backend', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue({
      ok: true,
      json: async () => ({
        detail: 'If the account exists and email delivery is configured, password reset instructions will be sent.',
      }),
    });

    render(
      <MemoryRouter>
        <Login />
      </MemoryRouter>,
    );

    fireEvent.click(screen.getByRole('button', { name: 'Forgot password?' }));
    fireEvent.change(screen.getAllByPlaceholderText('you@example.com').at(-1), {
      target: { value: 'buyer@example.com' },
    });
    fireEvent.click(screen.getAllByRole('button', { name: 'Continue' })[0]);

    await waitFor(() => {
      expect(globalThis.fetch).toHaveBeenCalledWith(
        expect.stringContaining('/api/users/password-reset/'),
        expect.objectContaining({ method: 'POST' }),
      );
    });
  });
});
