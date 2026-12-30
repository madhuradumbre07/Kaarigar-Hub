import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import ResetPassword from './ResetPassword';

vi.mock('../api/auth', () => ({
  ensureCsrfToken: vi.fn().mockResolvedValue('test-csrf'),
  readApiError: vi.fn().mockResolvedValue('Request failed'),
}));

describe('ResetPassword', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('confirms a password reset with the route uid and token', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue({
      ok: true,
      json: async () => ({ detail: 'Your password has been reset.' }),
    });

    render(
      <MemoryRouter initialEntries={['/reset-password/user-uid/reset-token']}>
        <Routes>
          <Route
            path="/reset-password/:uid/:token"
            element={<ResetPassword />}
          />
        </Routes>
      </MemoryRouter>,
    );

    const passwordInputs = screen.getAllByDisplayValue('');
    fireEvent.change(passwordInputs[0], { target: { value: 'NewPassword123!' } });
    fireEvent.change(passwordInputs[1], { target: { value: 'NewPassword123!' } });
    fireEvent.click(screen.getByRole('button', { name: 'Reset password' }));

    await waitFor(() => {
      expect(globalThis.fetch).toHaveBeenCalledWith(
        expect.stringContaining('/api/users/password-reset/confirm/'),
        expect.objectContaining({
          method: 'POST',
          body: expect.stringContaining('reset-token'),
        }),
      );
    });
  });
});
