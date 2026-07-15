/**
 * WebSocket Service for POMpil Real-time Notifications
 */

class WebSocketService {
  constructor() {
    this.ws = null;
    this.listeners = new Map();
    this.reconnectAttempts = 0;
    this.maxReconnectAttempts = 5;
    this.reconnectTimeout = 3000;
    this.url = 'ws://localhost:8000/ws';
  }

  connect() {
    if (this.ws && (this.ws.readyState === WebSocket.OPEN || this.ws.readyState === WebSocket.CONNECTING)) {
      return;
    }

    console.log('Connecting to POMpil WebSocket...');
    this.ws = new WebSocket(this.url);

    this.ws.onopen = () => {
      console.log('POMpil WebSocket connected.');
      this.reconnectAttempts = 0;
      this.emit('connection_change', { status: 'connected' });
    };

    this.ws.onmessage = (event) => {
      try {
        const payload = JSON.parse(event.data);
        if (payload.type) {
          this.emit(payload.type, payload);
        } else {
          // Fallback if generic string response
          this.emit('message', event.data);
        }
      } catch (err) {
        this.emit('message', event.data);
      }
    };

    this.ws.onclose = (event) => {
      console.log(`POMpil WebSocket closed: ${event.reason}`);
      this.emit('connection_change', { status: 'disconnected' });
      this.attemptReconnect();
    };

    this.ws.onerror = (error) => {
      console.error('POMpil WebSocket error:', error);
      this.emit('connection_change', { status: 'error', error });
    };
  }

  disconnect() {
    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }
  }

  attemptReconnect() {
    if (this.reconnectAttempts >= this.maxReconnectAttempts) {
      console.error('Max WebSocket reconnect attempts reached. Please reload.');
      return;
    }

    this.reconnectAttempts++;
    console.log(`Reconnecting WebSocket in ${this.reconnectTimeout}ms (Attempt ${this.reconnectAttempts}/${this.maxReconnectAttempts})...`);
    setTimeout(() => {
      this.connect();
    }, this.reconnectTimeout);
  }

  // Subscribe to WebSocket events
  subscribe(event, callback) {
    if (!this.listeners.has(event)) {
      this.listeners.set(event, new Set());
    }
    this.listeners.get(event).add(callback);
    
    // Return unsubscribe function
    return () => {
      const set = this.listeners.get(event);
      if (set) {
        set.delete(callback);
      }
    };
  }

  emit(event, data) {
    const set = this.listeners.get(event);
    if (set) {
      set.forEach(callback => {
        try {
          callback(data);
        } catch (err) {
          console.error(`Error in WebSocket listener for ${event}:`, err);
        }
      });
    }
  }

  send(data) {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(typeof data === 'string' ? data : JSON.stringify(data));
      return true;
    }
    return false;
  }
}

export const wsService = new WebSocketService();
export default wsService;
