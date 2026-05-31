/**
 * React hook for real-time simulation updates via WebSocket
 */
import { useEffect, useState, useRef } from 'react';
import { SimulationWebSocket, SimulationUpdate } from './websocket';

export interface SimulationStatus {
  status: 'pending' | 'running' | 'completed' | 'failed' | 'cancelled';
  progress?: string;
  percentComplete?: number;
  startedAt?: string;
  completedAt?: string;
  taskStatus?: string;
  error?: string;
}

export interface UseSimulationWebSocketOptions {
  simulationRunId: number;
  token: string;
  enabled?: boolean;
  onUpdate?: (update: SimulationUpdate) => void;
  onStatusChange?: (status: SimulationStatus) => void;
}

export interface UseSimulationWebSocketReturn {
  status: SimulationStatus | null;
  connectionStatus: 'connecting' | 'connected' | 'disconnected' | 'error';
  lastUpdate: SimulationUpdate | null;
  requestStatus: () => void;
  disconnect: () => void;
}

/**
 * Hook to connect to simulation WebSocket and receive real-time updates
 *
 * @example
 * ```tsx
 * const { status, connectionStatus, lastUpdate } = useSimulationWebSocket({
 *   simulationRunId: 123,
 *   token: authToken,
 *   onUpdate: (update) => console.log('Got update:', update),
 * });
 *
 * if (status?.status === 'running') {
 *   return <div>Progress: {status.percentComplete}%</div>;
 * }
 * ```
 */
export function useSimulationWebSocket({
  simulationRunId,
  token,
  enabled = true,
  onUpdate,
  onStatusChange,
}: UseSimulationWebSocketOptions): UseSimulationWebSocketReturn {
  const [connectionStatus, setConnectionStatus] = useState<'connecting' | 'connected' | 'disconnected' | 'error'>('disconnected');
  const [status, setStatus] = useState<SimulationStatus | null>(null);
  const [lastUpdate, setLastUpdate] = useState<SimulationUpdate | null>(null);
  const wsRef = useRef<SimulationWebSocket | null>(null);

  useEffect(() => {
    if (!enabled || !token) {
      return;
    }

    // Create WebSocket client
    const ws = new SimulationWebSocket(simulationRunId, token);
    wsRef.current = ws;

    // Subscribe to messages
    const unsubscribeMessages = ws.onMessage((update) => {
      setLastUpdate(update);

      // Update status from status messages
      if (update.type === 'status' && update.status) {
        const newStatus: SimulationStatus = {
          status: update.status as SimulationStatus['status'],
          progress: update.progress,
          percentComplete: update.percent_complete,
          startedAt: update.started_at,
          completedAt: update.completed_at,
          taskStatus: update.task_status,
        };
        setStatus(newStatus);

        if (onStatusChange) {
          onStatusChange(newStatus);
        }
      }

      // Update progress
      if (update.type === 'progress') {
        setStatus(prev => ({
          ...prev,
          status: 'running',
          progress: update.progress,
          percentComplete: update.percent_complete,
        }));
      }

      // Handle errors
      if (update.type === 'error') {
        setStatus(prev => ({
          ...prev,
          status: 'failed',
          error: update.error,
        }));
      }

      // Call custom update handler
      if (onUpdate) {
        onUpdate(update);
      }
    });

    // Subscribe to connection status
    const unsubscribeStatus = ws.onStatusChange((status) => {
      setConnectionStatus(status);
    });

    // Connect
    ws.connect();

    // Cleanup on unmount
    return () => {
      unsubscribeMessages();
      unsubscribeStatus();
      ws.disconnect();
      wsRef.current = null;
    };
  }, [simulationRunId, token, enabled, onUpdate, onStatusChange]);

  const requestStatus = () => {
    wsRef.current?.requestStatus();
  };

  const disconnect = () => {
    wsRef.current?.disconnect();
  };

  return {
    status,
    connectionStatus,
    lastUpdate,
    requestStatus,
    disconnect,
  };
}
