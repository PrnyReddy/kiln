export const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

export const MAX_FILE_BYTES = 2 * 1024 * 1024

export async function ping(signal) {
  const resp = await fetch(`${API_URL}/health`, { signal })
  return resp.ok
}

function messageFrom(body, status) {
  const detail = body?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) return detail.map((d) => d.msg).join('; ')
  return `The roaster hit an error (${status}). Try again.`
}

export async function roast({ file, resumeText, jdText }) {
  const form = new FormData()
  form.append('jd_text', jdText)
  if (file) form.append('resume_file', file)
  else form.append('resume_text', resumeText)

  let resp
  try {
    resp = await fetch(`${API_URL}/api/roast`, { method: 'POST', body: form })
  } catch {
    throw new Error(
      "Can't reach the roaster. The free server may still be waking up (up to a minute). Try again shortly.",
    )
  }
  let body = null
  try {
    body = await resp.json()
  } catch {
    /* non-JSON error page from the host */
  }
  if (!resp.ok) throw new Error(messageFrom(body, resp.status))
  return body
}
