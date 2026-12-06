import { useCallback, useEffect, useRef, useState } from 'react'

// Penyimpanan state halaman di sessionStorage: bertahan saat pindah menu dan refresh,
// hilang saat tab/browser ditutup. Objek File tidak bisa diserialisasi, jangan disimpan di sini.
//
// Kunci: `pertamina:v{VERSI}:{halaman}:{nama}`. Naikkan STORAGE_VERSION bila skema berubah;
// data versi lama otomatis diabaikan (dan dibersihkan lewat clearSessionPage).

export const STORAGE_VERSION = 1
const ROOT = 'pertamina:'
const PREFIX = `${ROOT}v${STORAGE_VERSION}:`

const storageKey = (page, name) => `${PREFIX}${page}:${name}`

/** sessionStorage bila tersedia (mode privat/SSR/akses diblokir bisa melempar error). */
function getStorage() {
  try {
    if (typeof window === 'undefined' || !window.sessionStorage) return null
    return window.sessionStorage
  } catch {
    return null
  }
}

/** Murni: nilai -> string JSON, atau null bila tidak dapat diserialisasi (siklik, BigInt, dst.). */
export function serializeValue(value) {
  try {
    const text = JSON.stringify({ d: value })
    return typeof text === 'string' ? text : null
  } catch {
    return null
  }
}

/** Murni: string JSON -> nilai; `fallback` bila kosong, rusak, atau bentuknya tidak sesuai. */
export function parseValue(text, fallback) {
  if (typeof text !== 'string') return fallback
  try {
    const obj = JSON.parse(text)
    if (obj && typeof obj === 'object' && 'd' in obj && obj.d !== undefined) return obj.d
  } catch { /* JSON rusak */ }
  return fallback
}

export function readSession(page, name, fallback) {
  const store = getStorage()
  if (!store) return fallback
  try {
    return parseValue(store.getItem(storageKey(page, name)), fallback)
  } catch {
    return fallback
  }
}

/** Tulis nilai; mengembalikan false bila gagal (kuota penuh, tidak dapat diserialisasi). */
export function writeSession(page, name, value) {
  const store = getStorage()
  const text = serializeValue(value)
  if (!store || text == null) return false
  try {
    store.setItem(storageKey(page, name), text)
    return true
  } catch {
    return false
  }
}

export function removeSession(page, name) {
  try { getStorage()?.removeItem(storageKey(page, name)) } catch { /* abaikan */ }
}

/** Hapus semua kunci satu halaman (semua versi skema), termasuk job aktif. */
export function clearSessionPage(page) {
  const store = getStorage()
  if (!store) return
  try {
    const doomed = []
    for (let i = 0; i < store.length; i++) {
      const key = store.key(i)
      if (key && key.startsWith(ROOT) && key.split(':')[2] === page) doomed.push(key)
    }
    doomed.forEach(k => store.removeItem(k))
  } catch { /* abaikan */ }
}

/**
 * Seperti useState, tetapi nilainya tersimpan di sessionStorage (kunci per halaman).
 * Bila nilai sama (===) dengan `initial`, kunci dihapus alih-alih ditulis, sehingga
 * "reset ke awal" otomatis membersihkan penyimpanan. Gunakan konstanta modul untuk
 * `initial` berupa objek/array agar perbandingan identitas bekerja.
 * @returns {[any, Function]} [nilai, setNilai]
 */
export function useSessionState(page, name, initial) {
  const initialRef = useRef(initial)
  const [value, setValue] = useState(() => {
    const stored = readSession(page, name, undefined)
    return stored !== undefined ? stored : initial
  })

  useEffect(() => {
    if (Object.is(value, initialRef.current)) removeSession(page, name)
    else writeSession(page, name, value)
  }, [page, name, value])

  return [value, setValue]
}

// ── Job aktif (untuk lanjut pantau setelah pindah menu / refresh) ─────────────

const ACTIVE_JOB = 'activeJob'

/** @returns {{id: string, action: string, startedAt: number}|null} (field tambahan boleh ada) */
export function loadActiveJob(page) {
  const job = readSession(page, ACTIVE_JOB, null)
  return job && typeof job.id === 'string' && job.id ? job : null
}

export function saveActiveJob(page, job) {
  writeSession(page, ACTIVE_JOB, { startedAt: Date.now(), ...job })
}

export function clearActiveJob(page) {
  removeSession(page, ACTIVE_JOB)
}

/**
 * Pengendali pembatalan polling: satu AbortController per proses; otomatis dibatalkan saat
 * komponen unmount. `begin()` membatalkan proses sebelumnya (mis. mount ganda StrictMode).
 */
export function useJobAbort() {
  const ref = useRef(null)
  useEffect(() => () => ref.current?.abort(), [])
  return useCallback(() => {
    ref.current?.abort()
    ref.current = new AbortController()
    return ref.current
  }, [])
}
