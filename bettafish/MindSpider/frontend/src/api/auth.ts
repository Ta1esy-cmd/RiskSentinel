import client from './client'

export interface PlatformStatus {
  platform: string
  status: string
  login_method: string
  last_verified_at: string | null
}

export async function fetchPlatformStatuses() {
  const res = await client.get<{ success: boolean; platforms: PlatformStatus[] }>('/auth/platforms')
  return res.data
}

export async function importCookie(platform: string, cookies: string | Record<string, any>, method: string = 'cookie') {
  const res = await client.post(`/auth/${platform}/cookie`, { cookies, method })
  return res.data
}

export async function verifyCookie(platform: string) {
  const res = await client.get(`/auth/${platform}/verify`)
  return res.data
}

export async function clearLogin(platform: string) {
  const res = await client.delete(`/auth/${platform}`)
  return res.data
}

export interface LoginState {
  success: boolean
  status: string
  qr_code?: string
  error?: string
  login_id?: string
}

export async function startLogin(platform: string, method: 'qrcode' | 'sms' = 'qrcode') {
  const res = await client.post<LoginState>(`/auth/${platform}/start-login`, { method })
  return res.data
}

export async function getLoginStatus(platform: string) {
  const res = await client.get<LoginState>(`/auth/${platform}/login-status`)
  return res.data
}

export async function sendSms(platform: string, phone: string) {
  const res = await client.post<{ success: boolean }>(`/auth/${platform}/send-sms`, { phone })
  return res.data
}

export async function verifySms(platform: string, code: string) {
  const res = await client.post<{ success: boolean }>(`/auth/${platform}/verify-sms`, { code })
  return res.data
}

export async function cancelLogin(platform: string) {
  const res = await client.post<{ success: boolean }>(`/auth/${platform}/cancel-login`)
  return res.data
}
