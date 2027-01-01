import { ReactNode } from 'react';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AuthProvider, useAuth } from '@/lib/auth-context';
import LoginPage from '../../login/page';
import OrganizationsPage from '../page';
import OrganizationDashboard from '../[orgId]/dashboard/page';
import ProjectsPage from '../[orgId]/projects/page';

const mockRouter = { push: jest.fn(), replace: jest.fn() };

jest.mock('next/navigation', () => ({
  useRouter: () => mockRouter,
  useParams: () => ({ orgId: '9' }),
}));
jest.mock('next/link', () => function Link({ children, href }: { children: ReactNode; href: string }) {
  return <a href={href}>{children}</a>;
});
jest.mock('@/components/PlotlyChart', () => () => null);

const originalFetch = global.fetch;
const request = jest.fn();
const profile = { id: 7, email: 'user@example.invalid', full_name: 'User' };

function response(data: unknown, status = 200) {
  return { ok: status >= 200 && status < 300, status, statusText: String(status), json: async () => data };
}

function mount(screenContent: ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } });
  render(
    <QueryClientProvider client={client}>
      <AuthProvider>{screenContent}</AuthProvider>
    </QueryClientProvider>
  );
  return client;
}

beforeEach(() => {
  global.fetch = request;
  request.mockReset();
  mockRouter.push.mockReset();
  localStorage.clear();
});

afterEach(() => {
  global.fetch = originalFetch;
  localStorage.clear();
});

it('shows public sign-in options without manufacturing organizations', async () => {
  mount(<OrganizationsPage />);
  expect(await screen.findByRole('link', { name: 'Sign In' })).toHaveAttribute('href', '/login');
  expect(screen.getByRole('link', { name: 'Create Account' })).toHaveAttribute('href', '/signup');
  expect(screen.queryByRole('button', { name: 'New Organization' })).toBeNull();
  expect(request).not.toHaveBeenCalled();
});

it('lets either creation action open the form, correct a duplicate slug and open the actual dashboard', async () => {
  localStorage.setItem('access_token', 'test-session');
  const payloads: unknown[] = [];
  request.mockImplementation(async (url: string, options: RequestInit) => {
    if (url.endsWith('/auth/me')) return response(profile);
    if (options.method === 'POST' && url.endsWith('/organizations')) {
      payloads.push(JSON.parse(String(options.body)));
      return payloads.length === 1
        ? response({ detail: 'Organization slug already exists' }, 400)
        : response({ id: 9 }, 201);
    }
    return response([]);
  });
  mount(<OrganizationsPage />);
  fireEvent.click(await screen.findByRole('button', { name: 'Create Organization' }));
  fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
  fireEvent.click(screen.getByRole('button', { name: 'New Organization' }));
  const name = screen.getByLabelText('Organization name');
  const slug = screen.getByLabelText('Organization slug');
  fireEvent.change(name, { target: { value: ' Étude du Littoral ' } });
  expect(slug).toHaveValue('etude-du-littoral');
  fireEvent.click(screen.getByRole('button', { name: 'Create Organization' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Organization slug already exists');
  fireEvent.change(slug, { target: { value: 'étude with spaces' } });
  expect(screen.getByRole('button', { name: 'Create Organization' })).toBeDisabled();
  fireEvent.change(slug, { target: { value: 'etude-2' } });
  fireEvent.click(screen.getByRole('button', { name: 'Create Organization' }));
  await waitFor(() => expect(mockRouter.push).toHaveBeenCalledWith('/orgs/9/dashboard'));
  expect(payloads).toEqual([
    { name: 'Étude du Littoral', slug: 'etude-du-littoral' },
    { name: 'Étude du Littoral', slug: 'etude-2' },
  ]);
  expect(localStorage.getItem('access_token')).toBe('test-session');
});

it('keeps a late profile failure from clearing a newer sign-in', async () => {
  localStorage.setItem('access_token', 'older');
  let completeOld!: (value: ReturnType<typeof response>) => void;
  const older = new Promise<ReturnType<typeof response>>(resolve => { completeOld = resolve; });
  request.mockImplementation(async (url: string, options: RequestInit) => {
    if (url.endsWith('/auth/login')) return response({ access_token: 'newer', refresh_token: 'second' });
    return (options.headers as Record<string, string>).Authorization === 'Bearer newer'
      ? response(profile) : older;
  });
  mount(<LoginPage />);
  const email = screen.getByLabelText('Email Address');
  const password = screen.getByLabelText('Password');
  expect(email).toHaveValue('');
  expect(password).toHaveValue('');
  fireEvent.change(email, { target: { value: profile.email } });
  fireEvent.change(password, { target: { value: 'testing-only' } });
  fireEvent.submit(screen.getByRole('button', { name: 'Sign In' }).closest('form')!);
  await waitFor(() => expect(mockRouter.push).toHaveBeenCalledWith('/orgs'));
  await act(async () => {
    completeOld(response({}, 401));
    await older;
  });
  expect(localStorage.getItem('access_token')).toBe('newer');
  expect(localStorage.getItem('refresh_token')).toBe('second');
});

it('preserves stored sessions through transient profile errors', async () => {
  localStorage.setItem('access_token', 'saved');
  localStorage.setItem('refresh_token', 'renewal');
  request.mockResolvedValue(response({}, 503));
  mount(<OrganizationsPage />);
  await screen.findByRole('link', { name: 'Sign In' });
  expect(screen.getByRole('alert')).toHaveTextContent('could not verify your saved session');
  expect(localStorage.getItem('access_token')).toBe('saved');
  expect(localStorage.getItem('refresh_token')).toBe('renewal');
});

it('switches organizations when another tab changes account without clearing the new token', async () => {
  localStorage.setItem('access_token', 'first');
  request.mockImplementation(async (url: string, options: RequestInit) => {
    const first = (options.headers as Record<string, string>).Authorization === 'Bearer first';
    if (url.endsWith('/auth/me')) return response({ ...profile, id: first ? 7 : 8 });
    return response([{
      id: first ? 9 : 10, name: first ? 'First lab' : 'Second lab', slug: first ? 'first' : 'second',
      billing_tier: 'free', project_count: 0, member_count: 1,
    }]);
  });
  const client = mount(<OrganizationsPage />);
  await screen.findByText('First lab');
  act(() => {
    localStorage.setItem('access_token', 'second');
    window.dispatchEvent(new StorageEvent('storage', { key: 'access_token', newValue: 'second' }));
  });
  expect(screen.queryByText('First lab')).toBeNull();
  await screen.findByText('Second lab');
  expect(client.getQueryData(['account', 7, 'organizations', 0])).toBeUndefined();
  expect(localStorage.getItem('access_token')).toBe('second');
});

it('refreshes an expired access token and removes only account queries on logout', async () => {
  function Controls() {
    const { user, logout } = useAuth();
    return user ? <button onClick={logout}>Sign out {user.email}</button> : null;
  }
  localStorage.setItem('access_token', 'expired');
  localStorage.setItem('refresh_token', 'renewal');
  request.mockResolvedValueOnce(response({}, 401))
    .mockResolvedValueOnce(response({ access_token: 'refreshed' }))
    .mockResolvedValueOnce(response(profile));
  const client = mount(<Controls />);
  const button = await screen.findByRole('button', { name: /Sign out/ });
  expect(localStorage.getItem('access_token')).toBe('refreshed');
  client.setQueryData(['account', 7, 'organizations'], [{ id: 9 }]);
  client.setQueryData(['archive'], 'public');
  fireEvent.click(button);
  expect(client.getQueryData(['account', 7, 'organizations'])).toBeUndefined();
  expect(client.getQueryData(['archive'])).toBe('public');
  expect(localStorage.getItem('access_token')).toBeNull();
});

it('reports a failed dashboard request instead of displaying zero activity', async () => {
  localStorage.setItem('access_token', 'saved');
  request.mockImplementation(async (url: string) => {
    if (url.endsWith('/auth/me')) return response(profile);
    if (url.endsWith('/dashboard')) return response({ detail: 'Stats unavailable' }, 503);
    return response({ id: 9, name: 'Survey', slug: 'survey' });
  });
  mount(<OrganizationDashboard />);
  expect(await screen.findByRole('alert')).toHaveTextContent('Stats unavailable');
  expect(screen.queryByText('Total Projects')).toBeNull();
});

it('filters projects with absent descriptions without invented status counts', async () => {
  localStorage.setItem('access_token', 'saved');
  request.mockResolvedValueOnce(response(profile)).mockResolvedValueOnce(response([
    { id: 8, name: 'Study', description: null, mission_count: 0, simulation_count: 0, created_at: '2024-01-01' },
  ]));
  mount(<ProjectsPage />);
  const search = await screen.findByRole('textbox', { name: 'Search projects' });
  expect(screen.getByText('No description provided')).toBeInTheDocument();
  expect(screen.queryByText('0 archived')).toBeNull();
  fireEvent.change(search, { target: { value: 'elsewhere' } });
  expect(screen.getByText('No projects found')).toBeInTheDocument();
  fireEvent.change(search, { target: { value: 'STUDY' } });
  expect(screen.getByText('Study')).toBeInTheDocument();
});
