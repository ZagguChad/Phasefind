import { useEffect, useState } from 'react';
import { wsService } from '../services/websocket';

/**
 * Custom hook to subscribe to specific WebSocket events
 */
export function useWebSocket(event, callback) {
  const [status, setStatus] = useState('disconnected');

  useEffect(() => {
    // Connect WebSocket
    wsService.connect();

    // Subscribe to connection changes
    const unsubConnection = wsService.subscribe('connection_change', (data) => {
      setStatus(data.status);
    });

    // Subscribe to requested event
    let unsubEvent = null;
    if (event && callback) {
      unsubEvent = wsService.subscribe(event, callback);
    }

    return () => {
      unsubConnection();
      if (unsubEvent) {
        unsubEvent();
      }
    };
  }, [event, callback]);

  return {
    status,
    send: (data) => wsService.send(data)
  };
}
export default useWebSocket;
