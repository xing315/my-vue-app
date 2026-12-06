import { reactive } from 'vue'

export const siteFeatures = reactive({})
let pending
let checkedAt = 0

export function refreshSiteFeatures(client) {
  if (pending) return pending
  if (!client.from || Date.now() - checkedAt < 60_000) return Promise.resolve()
  pending = Promise.resolve()
    .then(async () => {
      const { data, error } = await client
        .from('site_feature_configs')
        .select('feature_key,enabled,maintenance_message')
        .abortSignal(AbortSignal.timeout(2000))
      if (error) return
      for (const key of Object.keys(siteFeatures)) delete siteFeatures[key]
      for (const row of data || []) siteFeatures[row.feature_key] = row
    })
    .catch(() => {})
    .finally(() => {
      checkedAt = Date.now()
      pending = null
    })
  return pending
}
