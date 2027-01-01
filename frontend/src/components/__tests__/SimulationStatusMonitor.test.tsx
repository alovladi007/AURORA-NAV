import type { ReactNode } from 'react';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { SimulationStatusMonitor } from '../SimulationStatusMonitor';
import MissionDetailPage from '@/app/orgs/[orgId]/projects/[projectId]/missions/[missionId]/page';

jest.mock('next/navigation', () => ({
  useRouter: () => ({ push: jest.fn() }),
  useParams: () => ({ orgId: '4', projectId: '9', missionId: '12' }),
}));
jest.mock('next/link', () => function Link({ href, children }: { href: string; children: ReactNode }) {
  return <a href={href}>{children}</a>;
});
jest.mock('@/lib/auth-context', () => ({
  useAuth: () => ({ user: { id: 77 }, isLoading: false }),
}));

const originalFetch = global.fetch;
const request = jest.fn();
const props = { orgId: '4', projectId: '9', missionId: '12', simulationRunId: 5 };
const path = '/api/v1/organizations/4/projects/9/missions/12/runs';
const row = { run_id: 5, status: 'running', started_at: '2025-01-01T10:00:00', completed_at: null };

function response(data: unknown, status = 200) {
  return { ok: status < 400, status, statusText: String(status), json: async () => data };
}

async function tick(ms = 0) {
  await act(async () => { await jest.advanceTimersByTimeAsync(ms); });
}

beforeEach(() => {
  jest.useFakeTimers();
  request.mockReset();
  global.fetch = request;
  localStorage.setItem('access_token', 'test-token');
});

afterEach(() => {
  cleanup();
  jest.useRealTimers();
  global.fetch = originalFetch;
  localStorage.clear();
});

it('polls the scoped status URL with the current token and ignores callback identity changes', async () => {
  request.mockResolvedValueOnce(response({ ...row, status: 'pending', started_at: null }))
    .mockResolvedValueOnce(response({ ...row, progress: '3/4', percent_complete: 75, task_status: 'RUNNING' }))
    .mockResolvedValueOnce(response({ ...row, status: 'completed', completed_at: '2025-01-01T10:01:00Z' }));
  const first = jest.fn();
  const second = jest.fn();
  const view = render(<SimulationStatusMonitor {...props} onStatus={first} />);
  await tick();
  expect(screen.getByText('Pending')).toBeInTheDocument();
  const [url, options] = request.mock.calls[0];
  expect(url.endsWith(path + '/5/status')).toBe(true);
  expect(url).not.toContain('test-token');
  expect(options.method).toBe('GET');
  expect(options.cache).toBe('no-store');
  expect(options.headers.Authorization).toBe('Bearer test-token');
  localStorage.setItem('access_token', 'renewed');
  await tick(1500);
  view.rerender(<SimulationStatusMonitor {...props} onStatus={value => second(value)} />);
  expect(request).toHaveBeenCalledTimes(1);
  await tick(1500);
  expect(request.mock.calls[1][1].headers.Authorization).toBe('Bearer renewed');
  expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '75');
  expect(screen.getByText('3/4')).toBeInTheDocument();
  expect(screen.getByText('Worker status · RUNNING')).toBeInTheDocument();
  await tick(3000);
  expect(screen.getByText('Completed')).toBeInTheDocument();
  expect(screen.getByText('Finished')).toBeInTheDocument();
  expect(screen.queryByRole('progressbar')).toBeNull();
  await tick(30000);
  expect(request).toHaveBeenCalledTimes(3);
  expect(first).toHaveBeenCalledTimes(1);
  expect(second).toHaveBeenCalledTimes(2);
});

it.each(['failed', 'cancelled'])('stops on %s even if the task state still says running', async status => {
  request.mockResolvedValue(response({
    ...row, status, task_status: 'RUNNING', error_message: status === 'failed' ? 'Worker stopped.' : undefined,
  }));
  const onStatus = jest.fn();
  render(<SimulationStatusMonitor {...props} onStatus={onStatus} />);
  await tick(30000);
  expect(request).toHaveBeenCalledTimes(1);
  expect(onStatus).toHaveBeenCalledWith(expect.objectContaining({ status }));
  expect(screen.getByText(/Monitoring finished\./)).toBeInTheDocument();
  if (status === 'failed') expect(screen.getByRole('alert')).toHaveTextContent('Worker stopped.');
});

it('does not invent progress and clears scheduled checks on unmount', async () => {
  request.mockResolvedValue(response({ ...row, percent_complete: null, task_status: 'UNAVAILABLE' }));
  const view = render(<SimulationStatusMonitor {...props} />);
  await tick();
  expect(screen.getByText('Running')).toBeInTheDocument();
  expect(screen.queryByRole('progressbar')).toBeNull();
  view.unmount();
  await tick(30000);
  expect(request).toHaveBeenCalledTimes(1);
});

it('aborts an old request on run change and ignores a late response', async () => {
  let finish!: (value: ReturnType<typeof response>) => void;
  const slow = new Promise<ReturnType<typeof response>>(resolve => { finish = resolve; });
  request.mockReturnValueOnce(slow).mockResolvedValueOnce(response({ ...row, run_id: 6, status: 'completed' }));
  const onStatus = jest.fn();
  const view = render(<SimulationStatusMonitor {...props} onStatus={onStatus} />);
  await tick(9000);
  expect(request).toHaveBeenCalledTimes(1);
  view.rerender(<SimulationStatusMonitor {...props} simulationRunId={6} onStatus={onStatus} />);
  expect(request.mock.calls[0][1].signal.aborted).toBe(true);
  await tick();
  finish(response(row));
  await tick(9000);
  expect(request).toHaveBeenCalledTimes(2);
  expect(onStatus).toHaveBeenCalledTimes(1);
  expect(screen.getByText('Completed')).toBeInTheDocument();
});

it('aborts an in-flight request on unmount', async () => {
  request.mockReturnValue(new Promise(() => {}));
  const view = render(<SimulationStatusMonitor {...props} />);
  const signal = request.mock.calls[0][1].signal;
  expect(signal.aborted).toBe(false);
  view.unmount();
  expect(signal.aborted).toBe(true);
});

it('backs off on transient failures and recovers without parallel requests', async () => {
  request.mockResolvedValueOnce(response({ detail: 'Busy' }, 503))
    .mockRejectedValueOnce(new Error('Connection lost'))
    .mockResolvedValueOnce(response({ ...row, status: 'completed' }));
  render(<SimulationStatusMonitor {...props} />);
  await tick();
  expect(screen.getByRole('alert')).toHaveTextContent('Busy Retrying in 3 seconds.');
  await tick(3000);
  expect(screen.getByRole('alert')).toHaveTextContent('Retrying in 6 seconds.');
  await tick(5999);
  expect(request).toHaveBeenCalledTimes(2);
  await tick(1);
  expect(screen.getByText('Completed')).toBeInTheDocument();
  expect(screen.queryByRole('alert')).toBeNull();
});

it('aborts a stalled check before retrying', async () => {
  request.mockImplementationOnce((_url: string, options: RequestInit) => new Promise((_resolve, reject) => {
    options.signal?.addEventListener('abort', () => reject(new Error('Aborted')));
  })).mockResolvedValueOnce(response({ ...row, status: 'completed' }));
  render(<SimulationStatusMonitor {...props} />);
  await tick(15000);
  expect(screen.getByRole('alert')).toHaveTextContent('Status check timed out.');
  expect(request).toHaveBeenCalledTimes(1);
  await tick(3000);
  expect(screen.getByText('Completed')).toBeInTheDocument();
});

it('blocks anonymous checks and pauses on access denial until manually retried', async () => {
  localStorage.clear();
  request.mockResolvedValueOnce(response({ detail: 'Access denied' }, 403))
    .mockResolvedValueOnce(response({ ...row, status: 'completed' }));
  render(<SimulationStatusMonitor {...props} />);
  await tick(30000);
  expect(request).not.toHaveBeenCalled();
  localStorage.setItem('access_token', 'new-session');
  fireEvent.click(screen.getByRole('button', { name: 'Retry now' }));
  await tick(30000);
  expect(screen.getByRole('alert')).toHaveTextContent('Access denied');
  expect(request).toHaveBeenCalledTimes(1);
  fireEvent.click(screen.getByRole('button', { name: 'Retry now' }));
  await tick();
  expect(screen.getByText('Completed')).toBeInTheDocument();
});

it('rejects an unexpected run identity', async () => {
  request.mockResolvedValue(response({ ...row, run_id: 17 }));
  const onStatus = jest.fn();
  render(<SimulationStatusMonitor {...props} onStatus={onStatus} />);
  await tick(30000);
  expect(screen.getByRole('alert')).toHaveTextContent('unexpected run status');
  expect(request).toHaveBeenCalledTimes(1);
  expect(onStatus).not.toHaveBeenCalled();
});

it('explains the synthetic scenario and updates the mission row without a second list request', async () => {
  const mission = {
    name: 'Study', vehicle_model: 'Saved vehicle', waypoints: [{ time: 12 }],
    sensor_config: { example: true }, environment_config: { ocean: true }, mission_duration_estimate_s: 42,
  };
  const run = { id: 5, status: 'pending', simulation_type: 'single', created_at: '2025-01-01T10:00:00Z' };
  request.mockResolvedValueOnce(response(mission)).mockResolvedValueOnce(response([]))
    .mockResolvedValueOnce(response(run, 201)).mockResolvedValueOnce(response(row))
    .mockResolvedValueOnce(response({ ...row, status: 'completed', summary_metrics: { final_error_m: 1.5 } }));
  render(<MissionDetailPage />);
  await tick();
  fireEvent.click(screen.getByRole('button', { name: 'Run Simulation' }));
  expect(screen.getByRole('dialog')).toHaveTextContent('Only the selected simulation type');
  fireEvent.change(screen.getByRole('combobox'), { target: { value: 'ins_drift' } });
  fireEvent.click(screen.getByRole('button', { name: 'Launch Run' }));
  await tick();
  const [url, options] = request.mock.calls[2];
  expect(url.endsWith(path)).toBe(true);
  expect(options.method).toBe('POST');
  expect(JSON.parse(options.body)).toEqual({ simulation_type: 'single', parameters: { simulation_type: 'ins_drift' } });
  expect(screen.getByText('running')).toBeInTheDocument();
  await tick(3000);
  expect(screen.getByText('completed')).toBeInTheDocument();
  expect(screen.getByText(/final error: 1.50m/)).toBeInTheDocument();
  expect(screen.getByRole('checkbox')).toBeEnabled();
  expect(request).toHaveBeenCalledTimes(5);
});
