import {
  isLongFormProperty,
  propertyOptions,
  recordPrimaryValue,
  type LumiObjectDetail,
  type LumiProperty,
  type LumiRecord
} from '@lumi/client'
import { Badge, Button, Checkbox, Codicon, Input, RowButton, SearchField, Select } from '@lumi/kit'
import type { ReactNode } from 'react'

import { PAGE_SIZE, useObject, useRecords } from '../data'
import { EMPTY, excerpt, formatValue, isEmptyValue, knownType, multiValues } from '../format'
import { filterKind, isSortable, nextSort, toRecordsQuery, type FilterKind } from '../table-query'
import { useTypedText } from '../typed-text'
import type { OnOpenRecord, TableFilter, TableQuery } from '../types'
import { Empty, LoadError, LoadingRows } from './states'

function TypedInput({
  value,
  onCommit,
  ...rest
}: {
  value: string
  onCommit: (next: string) => void
  type?: string
  placeholder?: string
  'aria-label': string
}) {
  const [draft, setDraft] = useTypedText(value, onCommit)

  return <Input {...rest} className="lumi-filter-input" value={draft} onChange={event => setDraft(event.target.value)} />
}

const YES_NO = [
  { value: 'true', label: 'Yes' },
  { value: 'false', label: 'No' }
]

/** The control that sets one filter's value: it follows how the field is matched. */
function FilterValue({
  property,
  kind,
  filter,
  onChange
}: {
  property: LumiProperty
  kind: FilterKind
  filter: TableFilter
  onChange: (next: TableFilter) => void
}) {
  const label = `Filter by ${property.name}`

  switch (kind) {
    case 'contains':
      return (
        <TypedInput aria-label={label} placeholder="contains…" value={filter.value} onCommit={value => onChange({ ...filter, value })} />
      )
    case 'number':
      return (
        <TypedInput aria-label={label} type="number" placeholder="equals…" value={filter.value} onCommit={value => onChange({ ...filter, value })} />
      )
    case 'choice':
      return (
        <Select
          aria-label={label}
          placeholder="Any"
          value={filter.value}
          onValueChange={value => onChange({ ...filter, value })}
          options={propertyOptions(property).map(option => ({ value: option, label: option }))}
        />
      )
    case 'boolean':
      return (
        <Select aria-label={label} placeholder="Any" value={filter.value} onValueChange={value => onChange({ ...filter, value })} options={YES_NO} />
      )
    case 'dateRange':
      return (
        <>
          <Input
            type="date"
            className="lumi-filter-input"
            aria-label={`${property.name} from`}
            value={filter.value}
            onChange={event => onChange({ ...filter, value: event.target.value })}
          />
          <span className="lumi-muted">before</span>
          <Input
            type="date"
            className="lumi-filter-input"
            aria-label={`${property.name} before`}
            value={filter.to ?? ''}
            onChange={event => onChange({ ...filter, to: event.target.value })}
          />
        </>
      )
    default: {
      const unhandled: never = kind

      return unhandled
    }
  }
}

/** One value in a cell, drawn by the property's type. */
function Cell({ property, value }: { property: LumiProperty; value: unknown }): ReactNode {
  if (isEmptyValue(value)) {
    return <span className="lumi-muted">{EMPTY}</span>
  }

  const type = knownType(property.type)

  if (type === 'select' && typeof value === 'string') {
    return <Badge variant="outline">{value}</Badge>
  }

  if (type === 'multi_select') {
    return (
      <span className="lumi-links">
        {multiValues(value).map(item => (
          <Badge key={item} variant="outline">
            {item}
          </Badge>
        ))}
      </span>
    )
  }

  const text = formatValue(value, property)

  return type === 'text' || type === null ? excerpt(text) : text
}

function SortHeader({
  property,
  sort,
  onSort
}: {
  property: LumiProperty
  sort: TableQuery['sort']
  onSort: (field: string) => void
}) {
  const dir = sort?.field === property.slug ? sort.dir : null
  const numeric = property.type === 'number'

  if (!isSortable(property)) {
    return <th scope="col">{property.name}</th>
  }

  return (
    <th scope="col" className={numeric ? 'lumi-num' : undefined} aria-sort={dir === null ? 'none' : dir === 'asc' ? 'ascending' : 'descending'}>
      <RowButton
        className="lumi-sort"
        onClick={() => onSort(property.slug)}
        aria-label={`Sort by ${property.name}${dir === 'asc' ? ', now ascending' : dir === 'desc' ? ', now descending' : ''}`}
      >
        {property.name}
        {dir !== null && <Codicon name={dir === 'asc' ? 'arrow-up' : 'arrow-down'} className="lumi-muted" />}
      </RowButton>
    </th>
  )
}

function Rows({
  object,
  columns,
  rows,
  sort,
  onSort,
  onOpenRecord
}: {
  object: LumiObjectDetail
  columns: LumiProperty[]
  rows: LumiRecord[]
  sort: TableQuery['sort']
  onSort: (field: string) => void
  onOpenRecord: OnOpenRecord
}) {
  const primary = object.properties.find(property => property.slug === object.primary_property)

  return (
    <div className="lumi-table-scroll">
      <table className="lumi-table">
        <thead>
          <tr>
            {primary ? <SortHeader property={primary} sort={sort} onSort={onSort} /> : <th scope="col">Record</th>}
            {columns.map(property => (
              <SortHeader key={property.id} property={property} sort={sort} onSort={onSort} />
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map(record => (
            <tr key={record.id}>
              <td>
                <RowButton className="lumi-link" onClick={() => onOpenRecord(record.id)}>
                  {recordPrimaryValue(record, object)}
                </RowButton>
                {record.archived_at !== null && (
                  <>
                    {' '}
                    <Badge variant="muted">archived</Badge>
                  </>
                )}
              </td>
              {columns.map(property => (
                <td key={property.id} className={property.type === 'number' ? 'lumi-num' : undefined}>
                  <Cell property={property} value={record.values[property.slug]} />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

/**
 * One object's records as a table: typed columns, sort on a column, filters by
 * field, search, paging. Everything that decides the rows is in `query`, which
 * the host holds: the table changes it through `onQueryChange` and runs it
 * through `records.query`.
 */
export function RecordsTable({
  objectSlug,
  query,
  onQueryChange,
  onOpenRecord,
  onNewRecord
}: {
  objectSlug: string
  query: TableQuery
  onQueryChange: (next: TableQuery) => void
  onOpenRecord: OnOpenRecord
  onNewRecord: () => void
}) {
  const object = useObject(objectSlug)
  const kindOf = (property: LumiProperty) => filterKind(property, propertyOptions(property).length > 0)
  const properties = object.data?.properties ?? []
  const records = useRecords(object.data, toRecordsQuery(query, properties, kindOf))
  // A change of anything but the page starts again at the first page.
  const change = (patch: Partial<TableQuery>) => onQueryChange({ ...query, page: 1, ...patch })
  const [search, setSearch] = useTypedText(query.search ?? '', next => change({ search: next }))

  if (object.isPending) {
    return <LoadingRows rows={8} />
  }

  if (object.isError) {
    return <LoadError title="The object did not load" error={object.error} onRetry={() => void object.refetch()} />
  }

  if (!object.data) {
    return <Empty title="No such object" description={`This workspace has no object "${objectSlug}".`} />
  }

  const detail = object.data
  const filters = query.filters ?? []
  const page = query.page ?? 1
  const narrowed = !!query.search?.trim() || filters.length > 0
  const filterable = properties.filter(property => kindOf(property) !== null && !filters.some(filter => filter.field === property.slug))
  // Long text is read on the record, not in a cell.
  const columns = properties.filter(property => property.slug !== detail.primary_property && !isLongFormProperty(property))
  const setFilters = (next: TableFilter[]) => change({ filters: next })

  const toolbar = (
    <div className="lumi-toolbar">
      <div className="lumi-toolbar-row">
        <SearchField
          aria-label={`Search ${detail.name}`}
          placeholder={`Search ${detail.name.toLowerCase()}`}
          value={search}
          onChange={setSearch}
          loading={records.isFetching && !records.isPending}
        />
        {filterable.length > 0 && (
          <Select
            aria-label="Add a filter"
            placeholder="Add a filter"
            value=""
            onValueChange={field => field && setFilters([...filters, { field, value: '' }])}
            options={filterable.map(property => ({ value: property.slug, label: property.name }))}
          />
        )}
        <label className="lumi-check">
          <Checkbox
            aria-label="Show archived"
            checked={query.includeArchived === true}
            onCheckedChange={checked => change({ includeArchived: checked })}
          />
          <span>Show archived</span>
        </label>
        <Button size="sm" className="lumi-toolbar-end" onClick={onNewRecord}>
          New record
        </Button>
      </div>
      {filters.length > 0 && (
        <ul className="lumi-filters" aria-label="Filters">
          {filters.map((filter, index) => {
            const property = properties.find(candidate => candidate.slug === filter.field)
            const kind = property ? kindOf(property) : null
            const remove = () => setFilters(filters.filter((_, at) => at !== index))

            return (
              <li key={filter.field} className="lumi-filter">
                <span className="lumi-filter-name">{property?.name ?? filter.field}</span>
                {property && kind ? (
                  <FilterValue
                    property={property}
                    kind={kind}
                    filter={filter}
                    onChange={next => setFilters(filters.map((item, at) => (at === index ? next : item)))}
                  />
                ) : (
                  <span className="lumi-muted">This field is gone: the filter does nothing.</span>
                )}
                <Button variant="ghost" size="xs" onClick={remove} aria-label={`Remove the ${property?.name ?? filter.field} filter`}>
                  Remove
                </Button>
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )

  let body: ReactNode

  if (records.isPending) {
    body = <LoadingRows rows={8} />
  } else if (records.isError || !records.data) {
    body = <LoadError title="Records did not load" error={records.error} onRetry={() => void records.refetch()} />
  } else {
    const { rows, total } = records.data
    const first = (page - 1) * PAGE_SIZE
    const lastPage = Math.max(1, Math.ceil(total / PAGE_SIZE))

    if (total === 0) {
      body = narrowed ? (
        <Empty title="Nothing matches" description="No record matches this search and these filters.">
          <Button variant="outline" size="sm" onClick={() => onQueryChange({ includeArchived: query.includeArchived })}>
            Clear search and filters
          </Button>
        </Empty>
      ) : (
        <Empty title={`No ${detail.name.toLowerCase()} yet`} description="Records of this object show here.">
          <Button variant="outline" size="sm" onClick={onNewRecord}>
            Create the first one
          </Button>
        </Empty>
      )
    } else if (rows.length === 0) {
      // Rows left the list after the pager was drawn.
      body = (
        <Empty title="This page is past the end" description={`There are ${total} records now.`}>
          <Button variant="outline" size="sm" onClick={() => onQueryChange({ ...query, page: lastPage })}>
            Go to the last page
          </Button>
        </Empty>
      )
    } else {
      body = (
        <>
          <Rows
            object={detail}
            columns={columns}
            rows={rows}
            sort={query.sort ?? null}
            onSort={field => change({ sort: nextSort(query.sort ?? null, field) })}
            onOpenRecord={onOpenRecord}
          />
          <div className="lumi-pager">
            <span className="lumi-muted" aria-live="polite">
              {first + 1}–{first + rows.length} of {total}
            </span>
            <Button variant="outline" size="xs" disabled={page <= 1} onClick={() => onQueryChange({ ...query, page: page - 1 })}>
              Previous
            </Button>
            <Button variant="outline" size="xs" disabled={page >= lastPage} onClick={() => onQueryChange({ ...query, page: page + 1 })}>
              Next
            </Button>
          </div>
        </>
      )
    }
  }

  return (
    <div className="lumi-table-wrap">
      {toolbar}
      {body}
    </div>
  )
}
