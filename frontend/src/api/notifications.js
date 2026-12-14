import { api } from './http'

export const getNotifications = () => api('/api/notifications')

export const markNotificationsRead = (notificationId = null) =>
  api('/api/notifications/read', {
    method: 'POST',
    body: notificationId ? { notification_id: notificationId } : {},
  })
