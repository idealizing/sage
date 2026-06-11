import { request } from '@/shared/request'

export interface OssUploadResult {
  url: string
  filename: string
}

export function fetchUploadImage(file: File) {
  const formData = new FormData()
  formData.append('file', file)
  return request<{ status: string; data: OssUploadResult }>({
    url: '/oss/upload',
    method: 'POST',
    data: formData,
    headers: { 'Content-Type': 'multipart/form-data' }
  })
}
