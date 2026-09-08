export const isOwner = (user) => user?.app_metadata?.role === 'owner'

export function safeRedirect(value) {
  if (
    typeof value !== 'string' ||
    !value.startsWith('/') ||
    value.startsWith('//') ||
    /[\\\u0000-\u001f]/.test(value)
  )
    return '/'
  return value
}
