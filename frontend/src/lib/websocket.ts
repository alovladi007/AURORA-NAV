/**
 * WebSocket client for real-time simulation updates
 */

export interface SimulationUpdate {
  type: 'connected' | 'status' | 'progress' | 'result' | 'error' | 'pong';
  simulation_run_id?: number;
  status?: string;
  progress?: string;
  percent_complete?: number;
  started_at?: string;
  completed_at?: string;
  task_status?: string;
  error?: string;
  timestamp?: string;
}

export class SimulationWebSocket {
  private ws: WebSocket | null = null;
  private simulationRunId: number;
  private token: string;
  private reconnectAttempts = 0;
  private maxReconnectAttempts = 5;
  private reconnectDelay = 1000;
  private messageHandlers: Set<(update: SimulationUpdate) => void> = new Set();
  private statusHandlers: Set<(status: 'connecting' | 'connected' | 'disconnected' | 'error') => void> = new Set();
  private pingInterval: ReturnType<typeof setInterval> | null = null;

  constructor(simulationRunId: number, token: string) {
    this.simulationRunId = simulationRunId;
    this.token = token;
  }

  /**
   * Connect to the WebSocket endpoint
   */
  connect(): void {
    if (this.ws?.readyState === WebSocket.OPEN) {
      return;
    }

    this.notifyStatus('connecting');

    const wsUrl = this.getWebSocketUrl();
    this.ws = new WebSocket(wsUrl);

    this.ws.onopen = () => {
      console.log(`WebSocket connected: simulation ${this.simulationRunId}`);
      this.reconnectAttempts = 0;
      this.notifyStatus('connected');
      this.startPing();

      // Request initial status
      this.send({ type: 'get_status' });
    };

    this.ws.onmessage = (event) => {
      try {
        const update: SimulationUpdate = JSON.parse(event.data);
        this.handleMessage(update);
      } catch (error) {
        console.error('Failed to parse WebSocket message:', error);
      }
    };

    this.ws.onerror = (error) => {
      console.error('WebSocket error:', error);
      this.notifyStatus('error');
    };

    this.ws.onclose = () => {
      console.log('WebSocket disconnected');
      this.notifyStatus('disconnected');
      this.stopPing();
      this.attemptReconnect();
    };
  }

  /**
   * Disconnect from the WebSocket
   */
  disconnect(): void {
    this.reconnectAttempts = this.maxReconnectAttempts; // Prevent reconnection
    this.stopPing();

    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }
  }

  /**
   * Subscribe to simulation updates
   */
  onMessage(handler: (update: SimulationUpdate) => void): () => void {
    this.messageHandlers.add(handler);
    return () => this.messageHandlers.delete(handler);
  }

  /**
   * Subscribe to connection status changes
   */
  onStatusChange(handler: (status: 'connecting' | 'connected' | 'disconnected' | 'error') => void): () => void {
    this.statusHandlers.add(handler);
    return () => this.statusHandlers.delete(handler);
  }

  /**
   * Request current simulation status
   */
  requestStatus(): void {
    this.send({ type: 'get_status' });
  }

  /**
   * Subscribe to another simulation
   */
  subscribeToSimulation(simulationRunId: number): void {
    this.send({ type: 'subscribe', simulation_run_id: simulationRunId });
  }

  /**
   * Unsubscribe from a simulation
   */
  unsubscribeFromSimulation(simulationRunId: number): void {
    this.send({ type: 'unsubscribe', simulation_run_id: simulationRunId });
  }

  /**
   * Send a message to the server
   */
  private send(message: any): void {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(message));
    } else {
      console.warn('Cannot send message: WebSocket not connected');
    }
  }

  /**
   * Handle incoming message
   */
  private handleMessage(update: SimulationUpdate): void {
    this.messageHandlers.forEach(handler => {
      try {
        handler(update);
      } catch (error) {
        console.error('Error in message handler:', error);
      }
    });
  }

  /**
   * Notify status change
   */
  private notifyStatus(status: 'connecting' | 'connected' | 'disconnected' | 'error'): void {
    this.statusHandlers.forEach(handler => {
      try {
        handler(status);
      } catch (error) {
        console.error('Error in status handler:', error);
      }
    });
  }

  /**
   * Start periodic ping to keep connection alive
   */
  private startPing(): void {
    this.pingInterval = setInterval(() => {
      this.send({ type: 'ping' });
    }, 25000); // Ping every 25 seconds
  }

  /**
   * Stop ping interval
   */
  private stopPing(): void {
    if (this.pingInterval) {
      clearInterval(this.pingInterval);
      this.pingInterval = null;
    }
  }

  /**
   * Attempt to reconnect with exponential backoff
   */
  private attemptReconnect(): void {
    if (this.reconnectAttempts >= this.maxReconnectAttempts) {
      console.log('Max reconnect attempts reached');
      return;
    }

    const delay = this.reconnectDelay * Math.pow(2, this.reconnectAttempts);
    this.reconnectAttempts++;

    console.log(`Reconnecting in ${delay}ms (attempt ${this.reconnectAttempts}/${this.maxReconnectAttempts})`);

    setTimeout(() => {
      this.connect();
    }, delay);
  }

  /**
   * Get WebSocket URL
   */
  private getWebSocketUrl(): string {
    const apiUrl = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
    const wsProtocol = apiUrl.startsWith('https') ? 'wss' : 'ws';
    const wsHost = apiUrl.replace(/^https?:\/\//, '');
    return `${wsProtocol}://${wsHost}/api/v1/ws/simulations/${this.simulationRunId}?token=${this.token}`;
  }
}
