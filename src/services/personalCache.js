// Versioned partitions. Legacy sources are retained as backups, never deleted.
const LEGACY = { holdings: 'quant-holdings', journal: 'quant-trade-journal-v1' }
export const cacheKey = (kind, user) => `quant-${kind}-v2:${user?.id ? `user:${user.id}` : 'guest'}`
const identity = (kind, row) =>
  kind === 'holdings' ? row.code || row.symbol : row.client_record_id || row.id

function read(key) {
  const raw = localStorage.getItem(key)
  if (!raw) return []
  const rows = JSON.parse(raw)
  if (!Array.isArray(rows)) throw new Error('本机记录格式异常，原始数据已保留')
  return rows
}

export function writePersonal(kind, user, rows) {
  localStorage.setItem(cacheKey(kind, user), JSON.stringify(rows))
}

export function readPersonal(kind, user) {
  const key = cacheKey(kind, user)
  let rows = read(key)
  const marker = `${key}:legacy-migrated`
  if (LEGACY[kind] && user?.id && !localStorage.getItem(marker)) {
    const owned = read(LEGACY[kind]).filter((row) => row.user_id === user.id)
    const keys = new Set(rows.map((row) => identity(kind, row)))
    rows = [
      ...rows,
      ...owned
        .filter((row) => !keys.has(identity(kind, row)))
        .map((row) => ({
          ...row,
          client_record_id:
            kind === 'journal' ? row.client_record_id || row.id || crypto.randomUUID() : undefined,
          pending: kind === 'journal' || !row.id || row.pending === true,
        })),
    ]
    writePersonal(kind, user, rows)
    localStorage.setItem(marker, '1')
  }
  return rows
}

export function importCandidates(kind, user) {
  const imported = new Set(read(`${cacheKey(kind, user)}:imports`))
  const legacy = read(LEGACY[kind]).filter((row) => !row.user_id)
  const guest = user?.id ? readPersonal(kind, null) : []
  return [...legacy, ...guest]
    .map((row) => ({ ...row, importKey: row.legacy_source_key || JSON.stringify(row) }))
    .filter(
      (row, index, all) =>
        !imported.has(row.importKey) &&
        all.findIndex((other) => other.importKey === row.importKey) === index,
    )
}

export function importPersonal(kind, user, selected) {
  const rows = readPersonal(kind, user)
  const marker = `${cacheKey(kind, user)}:imports`
  const imported = new Set(read(marker))
  const keys = new Set(rows.map((row) => identity(kind, row)))
  for (const source of selected) {
    const { importKey, ...row } = source
    if (imported.has(importKey)) continue
    const item = { ...row, legacy_source_key: importKey, user_id: user?.id || null, pending: true }
    if (kind === 'journal') {
      item.client_record_id = row.client_record_id || row.id || crypto.randomUUID()
      item.id = item.client_record_id
    }
    if (!keys.has(identity(kind, item))) {
      rows.push(item)
      keys.add(identity(kind, item))
    }
  }
  writePersonal(kind, user, rows)
  localStorage.setItem(
    marker,
    JSON.stringify([...new Set([...read(marker), ...selected.map((row) => row.importKey)])]),
  )
  return rows
}

// Components invalidate this lease when the user changes or the view is destroyed.
export function createRequestScope() {
  let version = 0
  return {
    invalidate() {
      version++
    },
    start() {
      const current = ++version
      return () => version === current
    },
  }
}
