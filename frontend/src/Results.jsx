import { useState } from 'react'
import { Check, Copy } from 'lucide-react'

// Heat bands, hottest first. One firing cone bends for each band above the first that the score clears.
const BANDS = [
  [85, 'Kiln-hardened', 'Came out of the fire solid. Polish it and send it'],
  [70, 'Nearly fired', 'A strong fit with a few gaps worth fixing'],
  [50, 'Still soft', 'Relevant, but the job description has to squint to see it'],
  [30, 'Cracked in the kiln', 'Big gaps between what they ask for and what you show'],
  [0, 'Raw clay', 'A different job, or a resume that hides everything useful'],
]
const CONES = [30, 50, 70, 85]

function band(score) {
  return BANDS.find(([min]) => score >= min)
}

// A pyrometric cone: potters stand these in the kiln and they slump at set temperatures.
function Cone({ bent }) {
  return (
    <svg className={`cone ${bent ? 'bent' : ''}`} viewBox="0 0 24 48" aria-hidden="true">
      {bent ? (
        <path d="M7.5 43h9l-1.8-14c.4-7 4.2-11.6 8.3-10.6l-1 3c-3-.4-5.3 2.6-6.6 8.2z" />
      ) : (
        <path d="M7.5 43h9L13 7.2a1 1 0 0 0-2 0z" />
      )}
      <rect className="pad" x="3" y="43" width="18" height="3" rx="1" />
    </svg>
  )
}

function Score({ score }) {
  return (
    <div className="score" role="img" aria-label={`Match score ${score} out of 100`}>
      <p className="score-num">
        {score}
        <span>/100</span>
      </p>
      <div className="cones">
        {CONES.map((t) => (
          <div key={t} className="cone-cell">
            <Cone bent={score >= t} />
            <span>{t}</span>
          </div>
        ))}
      </div>
      <p className="cones-cap">A cone bends for each heat band the score clears</p>
    </div>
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

function Section({ id, title, aside, children }) {
  return (
    <section className="memo-sec" aria-labelledby={id}>
      <div className="memo-label">
        <h3 id={id}>{title}</h3>
        {aside && <p className="hint">{aside}</p>}
      </div>
      <div className="memo-body">{children}</div>
    </section>
  )
}

const pct = (x) => `${Math.round(x * 100)}%`

function Breakdown({ coverage, similarity }) {
  const sim = similarity
  return (
    <>
      <p className="formula">
        score = {Math.round(coverage.weight * 100)} × skill coverage + {Math.round(sim.weight * 100)} × similarity
      </p>
      {coverage.value !== null ? (
        <div className="row">
          <div className="row-head">
            <span>Skill coverage</span>
            <span className="pts">{coverage.points} pts</span>
          </div>
          <div className="bar" aria-hidden="true">
            <span style={{ width: pct(coverage.value) }} />
          </div>
          <p className="hint">
            {coverage.matched.length} of {coverage.jd_skill_count} skills named in the job appear in your resume (
            {pct(coverage.value)}), matched against about 130 tech skills and their aliases, so &ldquo;k8s&rdquo; counts
            as Kubernetes.
          </p>
        </div>
      ) : (
        <p className="hint">The job names none of the ~130 skills we track, so similarity carries the whole score.</p>
      )}
      <div className="row">
        <div className="row-head">
          <span>{sim.method === 'semantic' ? 'Semantic similarity' : 'Keyword similarity, fallback'}</span>
          <span className="pts">{sim.points} pts</span>
        </div>
        <div className="bar" aria-hidden="true">
          <span style={{ width: pct(sim.value) }} />
        </div>
        <p className="hint">
          {sim.method === 'semantic'
            ? `Each of ${sim.chunks} job requirements is embedded and matched to its closest resume line; this is the average of those best matches`
            : 'Cosine similarity of word frequencies, used because the embedding model was unavailable'}
          : raw {sim.raw.toFixed(3)}. Raw cosines between any resume and job sit in a narrow band, so {sim.bounds[0]}–
          {sim.bounds[1]} is stretched onto 0–100%, giving {pct(sim.value)}.
        </p>
      </div>
    </>
  )
}

// Show [X%]-style placeholders as blanks the reader has to fill in.
function Weakest({ items }) {
  return (
    <ol className="reqs">
      {items.map((m) => (
        <li key={m.requirement} className="req">
          <div className="row-head">
            <span>{m.requirement}</span>
            <span className="pts">{pct(m.value)}</span>
          </div>
          <div className="bar" aria-hidden="true">
            <span style={{ width: pct(m.value) }} />
          </div>
          <p className="hint">Closest line in your resume: {m.best_match}</p>
        </li>
      ))}
    </ol>
  )
}

function WithBlanks({ text }) {
  return text.split(/(\[[^\]]+\])/g).map((part, i) =>
    /^\[[^\]]+\]$/.test(part) ? (
      <mark key={i} className="blank">
        {part}
      </mark>
    ) : (
      part
    ),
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
        <del>{item.original}</del>
      </p>
      <p className="after">
        <WithBlanks text={item.rewrite} />
      </p>
      <div className="rewrite-foot">
        {item.why && <p className="why">{item.why}</p>}
        <button type="button" className="ghost" onClick={copy}>
          {copied ? (
            <Check size={16} strokeWidth={1.5} aria-hidden="true" />
          ) : (
            <Copy size={16} strokeWidth={1.5} aria-hidden="true" />
          )}
          {copied ? 'Copied' : 'Copy'}
        </button>
      </div>
    </li>
  )
}

export default function Results({ data, onRetry, retrying }) {
  const isMatch = data.mode === 'match'
  const [, label, blurb] = isMatch
    ? band(data.score)
    : [0, 'Straight roast', 'No job description, so no match score: an honest read of the resume on its own']
  const { coverage, similarity } = data
  const quota = data.llm_error?.kind === 'quota'
  const missingLower = new Set((coverage?.missing || []).map((s) => s.toLowerCase()))
  const extraKeywords = (data.keywords_to_add || []).filter((k) => !missingLower.has(k.toLowerCase()))

  return (
    <article className="memo" aria-labelledby="results-h">
      <h2 id="results-h" className="visually-hidden">
        Results
      </h2>

      <header className={`memo-head ${isMatch ? '' : 'no-score'}`}>
        {isMatch && <Score score={data.score} />}
        <div className="verdict">
          <p className="heat">{label}</p>
          <p className="blurb">{blurb}</p>
          {data.roast && <blockquote className="roast">{data.roast}</blockquote>}
          {data.verdict && (
            <p className="fix">
              <span>Biggest fix</span>
              {data.verdict}
            </p>
          )}
        </div>
      </header>

      {data.llm_error && (
        <div className="warn" role="alert">
          <p>
            <strong>{quota ? 'Out of free AI for today' : 'The AI cooled off'}</strong>
            {data.llm_error.message}{' '}
            {isMatch
              ? 'The score and skill gaps below are still accurate; only the roast and rewrites are missing.'
              : quota
                ? ''
                : 'Try again in a moment.'}
          </p>
          {!quota && (
            <button type="button" className="ghost" onClick={onRetry} disabled={retrying}>
              {retrying ? 'Trying…' : 'Try again'}
            </button>
          )}
        </div>
      )}
      {data.notes?.map((n) => (
        <p key={n} className="note">
          {n}
        </p>
      ))}

      {isMatch ? (
        <Section id="gaps-h" title="Skill gaps" aside="From the skills the job names, most-repeated first">
          <div className="gaps">
            <div>
              <h4>Missing from your resume</h4>
              <Chips items={coverage.missing} kind="miss" empty="Nothing missing from our skill list" />
              {extraKeywords.length > 0 && (
                <>
                  <h4>Other terms worth adding, if true</h4>
                  <Chips items={extraKeywords} kind="add" empty="" />
                </>
              )}
            </div>
            <div>
              <h4>Already in your resume</h4>
              <Chips items={coverage.matched} kind="hit" empty="No overlap with the job's named skills yet" />
            </div>
          </div>
        </Section>
      ) : (
        <Section
          id="spot-h"
          title="Skills a recruiter will spot"
          aside="Anything you use but don't see here is invisible to keyword filters"
        >
          <Chips
            items={data.resume_skills || []}
            kind="hit"
            empty="None of the ~130 skills we track. Name your tools explicitly"
          />
          <p className="hint nudge">Add a job description to see which of its skills you&rsquo;re missing.</p>
        </Section>
      )}

      {isMatch && similarity.weakest?.length > 0 && (
        <Section
          id="weak-h"
          title="Least covered requirements"
          aside="Job lines your resume answers worst. Add a bullet that speaks to each, if it's true"
        >
          <Weakest items={similarity.weakest} />
        </Section>
      )}

      {isMatch && (
        <Section id="how-h" title={`How we got ${data.score}`} aside="Every point, straight from the server's numbers">
          <Breakdown coverage={coverage} similarity={similarity} />
        </Section>
      )}

      {data.rewrites?.length > 0 && (
        <Section
          id="rw-h"
          title={isMatch ? 'Rewrites aimed at this job' : 'Rewrites for your weakest bullets'}
          aside="Facts kept, framing sharpened. Fill the highlighted blanks with real numbers and drop anything untrue"
        >
          <ol className="rewrites">
            {data.rewrites.map((r) => (
              <Rewrite key={r.original} item={r} />
            ))}
          </ol>
        </Section>
      )}
    </article>
  )
}
