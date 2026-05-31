/**
 * Real-time simulation status monitor component
 * Displays live updates from WebSocket connection
 */
'use client';

import React from 'react';
import { useSimulationWebSocket } from '@/lib/use-simulation-websocket';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Progress } from '@/components/ui/progress';

interface SimulationStatusMonitorProps {
  simulationRunId: number;
  token: string;
  showConnectionStatus?: boolean;
  onComplete?: () => void;
}

/**
 * Monitor and display real-time simulation progress
 *
 * @example
 * ```tsx
 * <SimulationStatusMonitor
 *   simulationRunId={123}
 *   token={authToken}
 *   onComplete={() => console.log('Simulation finished!')}
 * />
 * ```
 */
export function SimulationStatusMonitor({
  simulationRunId,
  token,
  showConnectionStatus = true,
  onComplete,
}: SimulationStatusMonitorProps) {
  const { status, connectionStatus, lastUpdate } = useSimulationWebSocket({
    simulationRunId,
    token,
    onStatusChange: (newStatus) => {
      if (newStatus.status === 'completed' && onComplete) {
        onComplete();
      }
    },
  });

  // Status badge styling
  const getStatusBadge = () => {
    if (!status) return <Badge variant="secondary">Unknown</Badge>;

    switch (status.status) {
      case 'pending':
        return <Badge variant="secondary">Pending</Badge>;
      case 'running':
        return <Badge variant="default" className="bg-blue-500">Running</Badge>;
      case 'completed':
        return <Badge variant="default" className="bg-green-500">Completed</Badge>;
      case 'failed':
        return <Badge variant="destructive">Failed</Badge>;
      case 'cancelled':
        return <Badge variant="secondary">Cancelled</Badge>;
      default:
        return <Badge variant="secondary">{status.status}</Badge>;
    }
  };

  // Connection status indicator
  const getConnectionIndicator = () => {
    const colors = {
      connecting: 'bg-yellow-500',
      connected: 'bg-green-500',
      disconnected: 'bg-gray-500',
      error: 'bg-red-500',
    };

    return (
      <div className="flex items-center gap-2 text-xs text-muted-foreground">
        <div className={`w-2 h-2 rounded-full ${colors[connectionStatus]}`} />
        <span className="capitalize">{connectionStatus}</span>
      </div>
    );
  };

  return (
    <Card>
      <CardHeader>
        <div className="flex items-center justify-between">
          <div>
            <CardTitle className="flex items-center gap-2">
              Simulation Status
              {getStatusBadge()}
            </CardTitle>
            <CardDescription>Run #{simulationRunId}</CardDescription>
          </div>
          {showConnectionStatus && getConnectionIndicator()}
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        {/* Progress Bar */}
        {status?.status === 'running' && status.percentComplete !== undefined && (
          <div className="space-y-2">
            <div className="flex justify-between text-sm">
              <span className="text-muted-foreground">Progress</span>
              <span className="font-medium">{status.percentComplete.toFixed(1)}%</span>
            </div>
            <Progress value={status.percentComplete} className="h-2" />
            {status.progress && (
              <p className="text-xs text-muted-foreground">{status.progress}</p>
            )}
          </div>
        )}

        {/* Timestamps */}
        {status && (
          <div className="grid grid-cols-2 gap-4 text-sm">
            {status.startedAt && (
              <div>
                <p className="text-muted-foreground">Started</p>
                <p className="font-medium">
                  {new Date(status.startedAt).toLocaleTimeString()}
                </p>
              </div>
            )}
            {status.completedAt && (
              <div>
                <p className="text-muted-foreground">Completed</p>
                <p className="font-medium">
                  {new Date(status.completedAt).toLocaleTimeString()}
                </p>
              </div>
            )}
          </div>
        )}

        {/* Error Message */}
        {status?.error && (
          <div className="rounded-md bg-red-50 dark:bg-red-950 p-3">
            <p className="text-sm text-red-800 dark:text-red-200">
              <strong>Error:</strong> {status.error}
            </p>
          </div>
        )}

        {/* Task Status (Celery) */}
        {status?.taskStatus && status.status === 'running' && (
          <div className="text-xs text-muted-foreground">
            Task status: {status.taskStatus}
          </div>
        )}

        {/* Last Update Timestamp */}
        {lastUpdate?.timestamp && (
          <div className="text-xs text-muted-foreground text-right">
            Last update: {new Date(lastUpdate.timestamp).toLocaleTimeString()}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
