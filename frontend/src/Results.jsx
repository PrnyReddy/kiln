import { useState } from 'react'

const HEAT = [
  [85, 'Kiln-hardened', 'Came out of the fire solid. Polish and send.'],
  [70, 'Nearly fired', 'Strong fit with a few gaps worth fixing.'],
  [50, 'Still soft', 'Relevant, but the job description has to squint to see it.'],
  [30, 'Cracked in the kiln', 'Big gaps between what they ask for and what you show.'],
  [0, 'Raw clay', 'Different job, or a resume that hides everything useful.'],
]

function heat(score) {
  return HEAT.find(([min]) => score >= min)
}

function Dial({ score }) {
  const r = 52
  const c = 2 * Math.PI * r
  return (
    <svg className="dial" viewBox="0 0 120 120" role="img" aria-label={`Match score ${score} out of 100`}>
      <circle cx="60" cy="60" r={r} className="dial-track" />
      <circle
        cx="60"
        cy="60"
        r={r}
        className="dial-fill"
        strokeDasharray={c}
        strokeDashoffset={c * (1 - score / 100)}
        transform="rotate(-90 60 60)"
      />
      <text x="60" y="66" textAnchor="middle" className="dial-num">
        {score}
      </text>
      <text x="60" y="84" textAnchor="middle" className="dial-of">
        / 100
      </text>
    </svg>
  )
}

function Chips({ items, kind, empty }) {
  if (!items.length) return <p className="hint">{empty}</p>
  return (
    <ul className="chips">
      {items.map((s) => (
        <li key={s} className={`chip chip-${kind}`}>
          {s}
        </li>
      ))}
    </ul>
  )
}

function Breakdown({ coverage, similarity, score }) {
  const pct = (x) => `${Math.round(x * 100)}%`
  const sim = similarity
  return (
    <section className="card breakdown" aria-labelledby="how-h">
      <h3 id="how-h">How we got {score}</h3>
      <p className="formula">
        score = {Math.round(coverage.weight * 100)} × skill coverage + {Math.round(sim.weight * 100)} × similarity
      </p>
      {coverage.value !== null ? (
        <div className="row">
          <div className="row-head">
            <span>Skill coverage</span>
            <strong>{coverage.points} pts</strong>
          </div>
          <div className="bar" aria-hidden="true">
            <span style={{ width: pct(coverage.value) }} />
          </div>
          <p className="hint">
            {coverage.matched.length} of {coverage.jd_skill_count} skills named in the job appear in your resume (
            {pct(coverage.value)}). Matched from a curated list of about 130 tech skills and their aliases, so
            &ldquo;k8s&rdquo; counts as Kubernetes.
          </p>
        </div>
      ) : (
        <p className="hint">The job names none of the ~130 skills we track, so similarity carries the whole score.</p>
      )}
      <div className="row">
        <div className="row-head">
          <span>{sim.method === 'semantic' ? 'Semantic similarity' : 'Keyword similarity (fallback)'}</span>
          <strong>{sim.points} pts</strong>
        </div>
        <div className="bar" aria-hidden="true">
          <span style={{ width: pct(sim.value) }} />
        </div>
        <p className="hint">
          {sim.method === 'semantic'
            ? 'Cosine similarity of AI embeddings of the two texts'
            : 'Cosine similarity of word frequencies, used because the embedding model was unavailable'}
          : raw {sim.raw.toFixed(3)}. Raw cosines between any resume and job sit in a narrow band, so we stretch{' '}
          {sim.bounds[0]}–{sim.bounds[1]} onto 0–100%, giving {pct(sim.value)}.
        </p>
      </div>
    </section>
  )
}

function Rewrite({ item }) {
  const [copied, setCopied] = useState(false)
  async function copy() {
    try {
      await navigator.clipboard.writeText(item.rewrite)
      setCopied(true)
      setTimeout(() => setCopied(false), 1600)
    } catch {
      /* clipboard blocked; the text is still selectable */
    }
  }
  return (
    <li className="rewrite">
      <p className="before">
        <span className="tag">Before</span>
        {item.original}
      </p>
      <p className="after">
        <span className="tag">After</span>
        {item.rewrite}
      </p>
      <div className="rewrite-foot">
        {item.why && <p className="why">{item.why}</p>}
        <button type="button" className="ghost" onClick={copy}>
          {copied ? 'Copied' : 'Copy'}
        </button>
      </div>
    </li>
  )
}

export default function Results({ data, onRetry, retrying }) {
  const isMatch = data.mode === 'match'
  const [, label, blurb] = isMatch
    ? heat(data.score)
    : [0, 'Straight roast', 'No job description, so no match score: just an honest read of the resume itself.']
  const { coverage, similarity } = data
  return (
    <section className="results" aria-labelledby="results-h">
      <h2 id="results-h" className="visually-hidden">
        Results
      </h2>

      <div className={`card verdict-card ${isMatch ? '' : 'no-dial'}`}>
        {isMatch && <Dial score={data.score} />}
        <div>
          <p className="heat">{label}</p>
          <p className="blurb">{blurb}</p>
          {data.roast && <blockquote className="roast">{data.roast}</blockquote>}
          {data.verdict && (
            <p className="verdict">
              <strong>Biggest fix:</strong> {data.verdict}
            </p>
          )}
        </div>
      </div>

      {data.llm_error && (
        <div className="card warn" role="alert">
          <p>
            <strong>The AI cooled off.</strong> {data.llm_error.message}{' '}
            {isMatch
              ? 'Your score and skill gaps below are still accurate; only the roast and rewrites are missing.'
              : 'Try again in a moment.'}
          </p>
          <button type="button" className="ghost" onClick={onRetry} disabled={retrying}>
            {retrying ? 'Trying…' : 'Try again'}
          </button>
        </div>
      )}
      {data.notes?.map((n) => (
        <p key={n} className="note">
          {n}
        </p>
      ))}

      {!isMatch && (
        <section className="card" aria-labelledby="spot-h">
          <h3 id="spot-h">Skills a recruiter will spot</h3>
          <p className="hint">
            What our scanner finds in your resume. Anything you use but don&rsquo;t see here is invisible to keyword
            filters. Add a job description to see which of its skills you&rsquo;re missing.
          </p>
          <Chips
            items={data.resume_skills || []}
            kind="hit"
            empty="None of the ~130 skills we track. Name your tools explicitly."
          />
        </section>
      )}

      {isMatch && (
        <div className="grid-2">
          <section className="card" aria-labelledby="missing-h">
            <h3 id="missing-h">Missing from your resume</h3>
            <p className="hint">Named in the job, absent from your resume. Most-repeated first.</p>
            <Chips items={coverage.missing} kind="miss" empty="Nothing missing from our skill list. Nice." />
            {data.keywords_to_add?.length > 0 && (
              <>
                <h4>Other terms worth adding, if true</h4>
                <Chips items={data.keywords_to_add} kind="add" empty="" />
              </>
            )}
          </section>
          <section className="card" aria-labelledby="matched-h">
            <h3 id="matched-h">Already in your resume</h3>
            <p className="hint">Skills the job asks for that your resume shows.</p>
            <Chips items={coverage.matched} kind="hit" empty="No overlap with the job's named skills yet." />
          </section>
        </div>
      )}

      {isMatch && <Breakdown coverage={coverage} similarity={similarity} score={data.score} />}

      {data.rewrites?.length > 0 && (
        <section className="card" aria-labelledby="rw-h">
          <h3 id="rw-h">{isMatch ? 'Rewrites aimed at this job' : 'Rewrites for your weakest bullets'}</h3>
          <p className="hint">
            Facts kept, framing sharpened. Fill in any [placeholders] with your real numbers, and drop anything that
            isn&rsquo;t true.
          </p>
          <ol className="rewrites">
            {data.rewrites.map((r) => (
              <Rewrite key={r.original} item={r} />
            ))}
          </ol>
        </section>
      )}
    </section>
  )
}
