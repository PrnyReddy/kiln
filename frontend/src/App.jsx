import { useEffect, useRef, useState } from 'react'
import { MAX_FILE_BYTES, ping, roast } from './api.js'
import Results from './Results.jsx'

const LOADING_LINES = [
  'Heating the kiln…',
  'Reading your bullets with a raised eyebrow…',
  'Counting the skills the job actually asked for…',
  'Sharpening the red pen…',
  'Asking the AI to be brutal but kind…',
  'Glazing the rewrites…',
]

const ACCEPT = '.pdf,.txt,.md'

function Flame() {
  return (
    <svg className="flame" viewBox="0 0 32 32" aria-hidden="true">
      <path d="M16 2c1 6 7 8 7 16a7 7 0 0 1-14 0c0-4 2-6 3-8 0 3 1 5 3 5-1-5 0-9 1-13z" fill="currentColor" />
      <path d="M16 17c.5 3 3 4 3 7a3 3 0 0 1-6 0c0-2 1.5-3 2-4 .3 1 .6 1.5 1 1.5-.3-1.6-.3-3 0-4.5z" fill="#ffd166" />
    </svg>
  )
}

function ServerStatus({ state }) {
  const text = {
    checking: 'Checking the kiln…',
    waking: 'Kiln warming up. The free server can take up to a minute after a nap.',
    ready: 'Kiln is hot.',
    down: 'Kiln unreachable right now. You can still try; it may wake up.',
  }[state]
  return (
    <p className={`status status-${state}`} role="status">
      <span className="dot" aria-hidden="true" />
      {text}
    </p>
  )
}

function useServerStatus() {
  const [state, setState] = useState('checking')
  useEffect(() => {
    let cancelled = false
    const slow = setTimeout(() => !cancelled && setState((s) => (s === 'checking' ? 'waking' : s)), 2500)
    async function attempt(tries) {
      try {
        const controller = new AbortController()
        const timer = setTimeout(() => controller.abort(), 20000)
        const ok = await ping(controller.signal)
        clearTimeout(timer)
        if (ok) return !cancelled && setState('ready')
      } catch {
        /* still asleep */
      }
      if (cancelled) return
      if (tries <= 1) return setState('down')
      setState('waking')
      setTimeout(() => attempt(tries - 1), 3000)
    }
    attempt(5)
    return () => {
      cancelled = true
      clearTimeout(slow)
    }
  }, [])
  return [state, setState]
}

export default function App() {
  const [server, setServer] = useServerStatus()
  const [mode, setMode] = useState('upload')
  const [file, setFile] = useState(null)
  const [resumeText, setResumeText] = useState('')
  const [jdText, setJdText] = useState('')
  const [dragging, setDragging] = useState(false)
  const [loading, setLoading] = useState(false)
  const [lineIndex, setLineIndex] = useState(0)
  const [error, setError] = useState('')
  const [result, setResult] = useState(null)
  const fileInput = useRef(null)
  const resultsRef = useRef(null)

  useEffect(() => {
    if (!loading) return
    const id = setInterval(() => setLineIndex((i) => (i + 1) % LOADING_LINES.length), 2400)
    return () => clearInterval(id)
  }, [loading])

  function pickFile(f) {
    setError('')
    if (!f) return
    const ok = /\.(pdf|txt|md)$/i.test(f.name)
    if (!ok) {
      setFile(null)
      return setError('Upload a PDF or .txt file. For Word documents, save as PDF first or paste the text.')
    }
    if (f.size > MAX_FILE_BYTES) {
      setFile(null)
      return setError('That file is over 2 MB. Upload a smaller PDF or paste the text.')
    }
    setFile(f)
  }

  const hasResume = mode === 'upload' ? Boolean(file) : resumeText.trim().length > 0
  const hasJd = jdText.trim().length > 0
  const canSubmit = hasResume && !loading

  async function submit(e) {
    e?.preventDefault()
    if (!canSubmit) {
      if (!hasResume) setError('Add your resume first: upload a file or paste the text.')
      return
    }
    setError('')
    setLoading(true)
    setLineIndex(0)
    try {
      const data = await roast({ file: mode === 'upload' ? file : null, resumeText, jdText })
      setResult(data)
      setServer('ready')
      requestAnimationFrame(() => resultsRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }))
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <>
      <header className="hero">
        <div className="wrap">
          <p className="brand">
            <Flame /> Kiln
          </p>
          <h1>
            Fire your resume against a <em>real</em> job before a recruiter does.
          </h1>
          <p className="lede">
            Drop in your resume for a straight roast and sharper bullets. Add a job description to also get a match
            score you can audit, the skills the job asks for that you never mention, and rewrites aimed at that role.
          </p>
          <ServerStatus state={server} />
        </div>
      </header>

      <main className="wrap">
        <form className="kitchen" onSubmit={submit} noValidate>
          <section className="card" aria-labelledby="resume-h">
            <div className="card-head">
              <h2 id="resume-h">
                <span className="step">1</span> Your resume
              </h2>
              <div className="tabs" role="tablist" aria-label="Resume input">
                <button
                  type="button"
                  role="tab"
                  aria-selected={mode === 'upload'}
                  className={mode === 'upload' ? 'on' : ''}
                  onClick={() => setMode('upload')}
                >
                  Upload
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={mode === 'paste'}
                  className={mode === 'paste' ? 'on' : ''}
                  onClick={() => setMode('paste')}
                >
                  Paste
                </button>
              </div>
            </div>

            {mode === 'upload' ? (
              <div
                className={`drop ${dragging ? 'dragging' : ''} ${file ? 'has-file' : ''}`}
                onDragOver={(e) => {
                  e.preventDefault()
                  setDragging(true)
                }}
                onDragLeave={() => setDragging(false)}
                onDrop={(e) => {
                  e.preventDefault()
                  setDragging(false)
                  pickFile(e.dataTransfer.files?.[0])
                }}
              >
                <input
                  ref={fileInput}
                  id="resume-file"
                  type="file"
                  accept={ACCEPT}
                  className="visually-hidden"
                  onChange={(e) => pickFile(e.target.files?.[0])}
                />
                {file ? (
                  <>
                    <p className="file-name">{file.name}</p>
                    <p className="hint">{(file.size / 1024).toFixed(0)} KB · ready for the kiln</p>
                    <button type="button" className="link" onClick={() => fileInput.current?.click()}>
                      Choose a different file
                    </button>
                  </>
                ) : (
                  <>
                    <label htmlFor="resume-file" className="drop-label">
                      Drop a PDF here, or <span className="link">browse</span>
                    </label>
                    <p className="hint">PDF or .txt, up to 2 MB. Scanned image PDFs have no text to read.</p>
                  </>
                )}
              </div>
            ) : (
              <>
                <label htmlFor="resume-text" className="visually-hidden">
                  Resume text
                </label>
                <textarea
                  id="resume-text"
                  value={resumeText}
                  onChange={(e) => setResumeText(e.target.value)}
                  placeholder="Paste your resume text here…"
                  maxLength={20000}
                />
                <p className="count">{resumeText.length.toLocaleString()} / 20,000</p>
              </>
            )}
          </section>

          <section className="card" aria-labelledby="jd-h">
            <div className="card-head">
              <h2 id="jd-h">
                <span className="step">2</span> The job description <span className="optional">optional</span>
              </h2>
            </div>
            <label htmlFor="jd-text" className="visually-hidden">
              Job description text
            </label>
            <textarea
              id="jd-text"
              value={jdText}
              onChange={(e) => setJdText(e.target.value)}
              placeholder="Paste a job posting to get a match score, missing skills and job-targeted rewrites. Leave it empty for a straight roast of your resume."
              maxLength={15000}
            />
            <p className="count">{jdText.length.toLocaleString()} / 15,000</p>
          </section>

          <div className="actions">
            <button type="submit" className="fire" disabled={loading} aria-busy={loading}>
              {loading ? 'Firing…' : hasJd ? 'Fire it against the job' : 'Just roast it'}
            </button>
            <p className="privacy">
              Nothing is stored on our server: no accounts, no database, no logs of your text. To score and roast it,
              your text is sent to AI models through OpenRouter, whose providers&rsquo; own policies apply; free models
              may log prompts. Don&rsquo;t paste anything you wouldn&rsquo;t share with an AI service.
            </p>
          </div>

          <div aria-live="polite" className="live">
            {loading && <p className="loading-line">{LOADING_LINES[lineIndex]}</p>}
            {error && (
              <p className="error" role="alert">
                {error}
              </p>
            )}
          </div>
        </form>

        <div ref={resultsRef}>{result && <Results data={result} onRetry={submit} retrying={loading} />}</div>
      </main>

      <footer className="wrap footer">
        <p>
          Built by Pranay Reddy. <a href="https://github.com/PrnyReddy/kiln">Source on GitHub</a> ·{' '}
          <a href="https://github.com/PrnyReddy/kiln#how-the-score-works">How the score works</a>
        </p>
      </footer>
    </>
  )
}
