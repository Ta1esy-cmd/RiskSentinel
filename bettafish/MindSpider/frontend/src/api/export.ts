import client from './client'

export async function createExport(data: {
  format: string
  filters?: Record<string, any>
}) {
  const res = await client.post('/export', data)
  return res.data
}

export async function fetchExportStatus(exportId: string) {
  const res = await client.get(`/export/${exportId}/status`)
  return res.data
}

export function getExportDownloadUrl(exportId: string): string {
  return `/api/v1/export/${exportId}/download`
}
