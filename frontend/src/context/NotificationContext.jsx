import React, { useState, useEffect, useCallback, useRef } from 'react';
import api, { hasValidStoredToken } from '../services/api';
import { useAuth } from '../hooks/useAuth';
import { realtimeService } from '../services/realtimeService';
import { NotificationContext } from './contexts';

export const NotificationProvider = ({ children }) => {
  const { user } = useAuth();
  const [notifications, setNotifications] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const pollIntervalRef = useRef(null);

  const clearNotifications = useCallback(() => {
    setNotifications([]);
    setUnreadCount(0);
  }, []);

  const stopPolling = useCallback(() => {
    if (pollIntervalRef.current) {
      clearInterval(pollIntervalRef.current);
      pollIntervalRef.current = null;
    }
  }, []);

  const fetchNotifications = useCallback(async () => {
    if (!user?.id || !hasValidStoredToken()) {
      stopPolling();
      clearNotifications();
      return;
    }

    try {
      const [listRes, countRes] = await Promise.all([
        api.get('/notifications'),
        api.get('/notifications/unread-count')
      ]);
      setNotifications(listRes.data || []);
      setUnreadCount(countRes.data?.unread_count || 0);
    } catch (err) {
      if (err.response?.status === 401) {
        stopPolling();
        clearNotifications();
        return;
      }
      console.error("Failed fetching notifications:", err);
    }
  }, [user?.id, stopPolling, clearNotifications]);

  useEffect(() => {
    const handleSessionExpired = () => {
      stopPolling();
      clearNotifications();
    };
    window.addEventListener('auth:session-expired', handleSessionExpired);

    let sub = null;
    let isMounted = true;

    const init = async () => {
      if (!user?.id || !hasValidStoredToken()) {
        stopPolling();
        if (isMounted) {
          setNotifications([]);
          setUnreadCount(0);
        }
        return;
      }

      await fetchNotifications();

      if (!isMounted || !hasValidStoredToken()) return;

      sub = realtimeService.subscribeToNotifications(user.id, (payload) => {
        if (payload.eventType === 'INSERT') {
          setNotifications(prev => [payload.new, ...prev]);
          setUnreadCount(prev => prev + 1);
        } else if (payload.eventType === 'UPDATE') {
          setNotifications(prev => prev.map(n => n.id === payload.new.id ? payload.new : n));
        } else {
          fetchNotifications();
        }
      });

      stopPolling();
      pollIntervalRef.current = setInterval(() => {
        if (hasValidStoredToken()) {
          fetchNotifications();
        } else {
          stopPolling();
        }
      }, 45000);
    };

    void init();

    return () => {
      isMounted = false;
      window.removeEventListener('auth:session-expired', handleSessionExpired);
      stopPolling();
      if (sub?.unsubscribe) sub.unsubscribe();
    };
  }, [user?.id, fetchNotifications, stopPolling, clearNotifications]);

  const markAsRead = async (id) => {
    try {
      await api.patch(`/notifications/${id}/read`);
      setNotifications(prev => prev.map(n => n.id === id ? { ...n, is_read: true } : n));
      setUnreadCount(prev => Math.max(0, prev - 1));
    } catch (err) {
      console.error(err);
    }
  };

  const markAllAsRead = async () => {
    try {
      await api.patch('/notifications/read-all');
      setNotifications(prev => prev.map(n => ({ ...n, is_read: true })));
      setUnreadCount(0);
    } catch (err) {
      console.error(err);
    }
  };

  return (
    <NotificationContext.Provider value={{
      notifications,
      unreadCount,
      refresh: fetchNotifications,
      markAsRead,
      markAllAsRead
    }}>
      {children}
    </NotificationContext.Provider>
  );
};
