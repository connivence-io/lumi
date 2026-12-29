import type { OnOpenRecord } from '../types'
import { RecordView } from './record-view'
import { Empty } from './states'

/** One record beside the main area. Empty until the person picks a record. */
export function RecordPane({ recordId, onOpenRecord }: { recordId: string | null; onOpenRecord: OnOpenRecord }) {
  return (
    <section className="lumi-page lumi-pane" aria-label="Lumi record">
      <div className="lumi-body">
        {recordId === null ? (
          <Empty title="No record selected" description="Open a record and choose Show in side pane." />
        ) : (
          <RecordView key={recordId} recordId={recordId} onOpenRecord={onOpenRecord} />
        )}
      </div>
    </section>
  )
}
