import { useActivity } from '../data'
import { actorLabel, changeSummary, formatWhen } from '../format'
import { LoadError, LoadingRows } from './states'

/** Who changed a record, what and when, newest first. */
export function ActivityTrail({ recordId }: { recordId: string }) {
  const activity = useActivity(recordId)
  const events = activity.data ?? []

  return (
    <section className="lumi-activity" aria-label="Activity">
      <h3 className="lumi-section-title">Activity</h3>
      {activity.isPending ? (
        <LoadingRows rows={2} label="Loading the activity" />
      ) : activity.isError ? (
        <LoadError title="The activity did not load" error={activity.error} onRetry={() => void activity.refetch()} />
      ) : events.length === 0 ? (
        <p className="lumi-muted">No change is recorded for this record.</p>
      ) : (
        <ol className="lumi-list">
          {events.map(event => (
            <li key={event.id} className="lumi-event">
              <span className="lumi-event-what">{changeSummary(event)}</span>
              <span className="lumi-muted">{actorLabel(event)}</span>
              <time className="lumi-muted lumi-event-when" dateTime={event.created_at}>
                {formatWhen(event.created_at)}
              </time>
            </li>
          ))}
        </ol>
      )}
    </section>
  )
}
