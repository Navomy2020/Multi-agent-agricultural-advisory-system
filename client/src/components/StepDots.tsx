/** Where the farmer is: Photo, Questions, Result, Plan. Icons only, hidden from screen readers:
 *  there are no message keys for the step names yet, and each screen already has its own heading. */
const STEPS = ['📷', '❓', '🔎', '📋']

export default function StepDots({ current }: { current: number }) {
  return (
    <ol className="steps" aria-hidden="true">
      {STEPS.map((icon, i) => (
        <li key={i} className={i < current ? 'done' : i === current ? 'current' : undefined}>
          <span>{i < current ? '✓' : icon}</span>
        </li>
      ))}
    </ol>
  )
}
