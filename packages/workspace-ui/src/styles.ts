// The views' stylesheet, as a function of the host's theme tokens. Every class
// starts with `lumi-`; every colour is a token. The host decides how the text
// reaches the page: a view never styles itself another way.
import type { LumiTokens } from './host/contract'

export function viewCss(t: LumiTokens): string {
  return `
.lumi-page{display:flex;flex-direction:column;height:100%;min-height:0;color:${t.text};font-size:13px;line-height:1.45}
.lumi-header{display:flex;align-items:center;gap:8px;flex-shrink:0;padding:10px 16px;border-bottom:1px solid ${t.strokeSubtle}}
.lumi-header-action{margin-left:auto}
.lumi-body{flex:1;min-height:0;overflow:auto;padding:12px 16px}
.lumi-pane .lumi-body{padding:10px 12px}
.lumi-crumbs{display:flex;align-items:center;gap:6px;min-width:0;font-weight:500}
.lumi-crumb{display:inline-flex;align-items:center;gap:6px;min-width:0;white-space:nowrap}
.lumi-muted{color:${t.textTertiary}}
.lumi-mono{font-family:${t.fontMono};font-size:11px}
.lumi-num{text-align:right;font-variant-numeric:tabular-nums}
.lumi-prewrap{white-space:pre-wrap}
.lumi-link{color:${t.text};font:inherit;text-align:left;cursor:pointer;border-radius:3px}
.lumi-link:hover{color:${t.accent};text-decoration:underline}
.lumi-link:focus-visible,.lumi-row:focus-visible,.lumi-card-button:focus-visible,.lumi-sort:focus-visible,.lumi-status:focus-visible{outline:1px solid ${t.accent};outline-offset:1px}
.lumi-links{display:inline-flex;flex-wrap:wrap;gap:6px}
.lumi-list{display:flex;flex-direction:column;gap:2px;margin:0;padding:0;list-style:none}
.lumi-row{display:flex;align-items:center;gap:8px;width:100%;padding:6px 8px;border-radius:4px;color:${t.text};font:inherit;text-align:left;cursor:pointer}
.lumi-row:hover{background:${t.rowHover}}
.lumi-row-title{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:500}
.lumi-table-wrap{display:flex;flex-direction:column;gap:8px}
.lumi-table{width:100%;border-collapse:collapse}
.lumi-table th{padding:6px 8px;border-bottom:1px solid ${t.stroke};color:${t.textSecondary};font-size:11px;font-weight:500;text-align:left;white-space:nowrap}
.lumi-table td{padding:6px 8px;border-bottom:1px solid ${t.strokeSubtle};color:${t.textSecondary};white-space:nowrap}
.lumi-table td:first-child{color:${t.text};font-weight:500}
.lumi-table tbody tr:hover{background:${t.rowHover}}
.lumi-table-scroll{overflow-x:auto}
.lumi-table th.lumi-num{text-align:right}
.lumi-sort{display:inline-flex;align-items:center;gap:4px;color:inherit;font:inherit;cursor:pointer;border-radius:3px}
.lumi-sort:hover{color:${t.text}}
.lumi-toolbar{display:flex;flex-direction:column;gap:6px}
.lumi-toolbar-row{display:flex;flex-wrap:wrap;align-items:center;gap:12px}
.lumi-check{display:inline-flex;align-items:center;gap:6px;color:${t.textSecondary};cursor:pointer}
.lumi-filters{display:flex;flex-direction:column;gap:4px;margin:0;padding:0;list-style:none}
.lumi-filter{display:flex;flex-wrap:wrap;align-items:center;gap:8px}
.lumi-filter-name{min-width:96px;color:${t.textSecondary}}
.lumi-filter-input{width:auto;min-width:140px}
.lumi-pager{display:flex;align-items:center;justify-content:flex-end;gap:8px}
.lumi-record{display:flex;flex-direction:column;gap:12px;max-width:720px}
.lumi-record-head{display:flex;align-items:center;gap:8px}
.lumi-record-title{margin:0;font-size:16px;font-weight:600}
.lumi-record-actions{display:inline-flex;gap:8px;margin-left:auto}
.lumi-section-title{margin:0 0 6px;color:${t.textSecondary};font-size:11px;font-weight:600;letter-spacing:.04em;text-transform:uppercase}
.lumi-form{display:flex;flex-direction:column;gap:10px}
.lumi-field-name{padding-top:4px;color:${t.textTertiary}}
.lumi-field-value{display:flex;flex-direction:column;gap:4px;min-width:0;overflow-wrap:anywhere}
.lumi-note{font-size:11px}
.lumi-field-problem{color:${t.danger}}
.lumi-long{display:flex;flex-direction:column;gap:4px;min-width:0}
.lumi-long-actions{display:flex;align-items:center;gap:8px}
.lumi-textarea{width:100%;font-family:${t.fontMono};font-size:12px}
.lumi-markdown{min-width:0;overflow-wrap:anywhere}
.lumi-doc{font-size:14px;line-height:1.6}
.lumi-doc-text{padding-bottom:8px;border-bottom:1px solid ${t.strokeSubtle}}
.lumi-choices{display:flex;flex-wrap:wrap;gap:4px 12px}
.lumi-relation{display:flex;flex-direction:column;gap:6px;min-width:0}
.lumi-chip{display:inline-flex;align-items:center;gap:2px;padding:0 2px 0 8px;border:1px solid ${t.strokeSubtle};border-radius:999px}
.lumi-skeleton-chip{width:96px}
.lumi-savebar{position:sticky;bottom:0;display:flex;flex-direction:column;gap:6px;padding:8px 0;border-top:1px solid ${t.stroke};background:inherit}
.lumi-savebar-actions{display:flex;gap:8px}
.lumi-activity{display:flex;flex-direction:column}
.lumi-event{display:flex;flex-wrap:wrap;align-items:baseline;gap:8px;padding:4px 0;border-bottom:1px solid ${t.strokeSubtle}}
.lumi-event-what{flex:1;min-width:120px}
.lumi-event-when{font-variant-numeric:tabular-nums}
.lumi-needs{display:flex;flex-direction:column;gap:8px;max-width:720px}
.lumi-requests{display:flex;flex-direction:column;gap:10px;margin:0;padding:0;list-style:none}
.lumi-request{display:flex;flex-direction:column;gap:6px;padding:10px 12px;border:1px solid ${t.stroke};border-radius:6px}
.lumi-request-head{display:flex;align-items:center;gap:8px}
.lumi-request-title{flex:1;min-width:0;font-weight:600;overflow-wrap:anywhere}
.lumi-request-meta{display:flex;flex-wrap:wrap;align-items:center;gap:4px 12px;font-size:11px}
.lumi-request-about{display:flex;flex-wrap:wrap;align-items:center;gap:8px}
.lumi-request-inline{max-width:420px}
.lumi-request-settled{gap:4px}
.lumi-request-resolved{display:flex;flex-wrap:wrap;align-items:center;gap:8px}
.lumi-request-choices{display:flex;flex-direction:column;align-items:flex-start;gap:6px}
.lumi-request-answer{display:flex;flex-direction:column;gap:4px}
.lumi-request-actions{display:flex;flex-wrap:wrap;align-items:center;gap:8px}
.lumi-status{display:inline-flex;align-items:center;gap:4px;padding:0 6px;color:${t.textSecondary};font:inherit;font-size:11px;cursor:pointer;border-radius:3px}
.lumi-status:hover{color:${t.text};background:${t.rowHover}}
.lumi-toolbar-end{margin-left:auto}
.lumi-record-foot{display:flex;flex-wrap:wrap;gap:12px;font-size:11px}
.lumi-fields{display:flex;flex-direction:column;margin:0}
.lumi-field{display:grid;grid-template-columns:minmax(96px,160px) minmax(0,1fr);gap:12px;padding:6px 0;border-bottom:1px solid ${t.strokeSubtle}}
.lumi-field dt{color:${t.textTertiary}}
.lumi-field dd{margin:0;min-width:0;overflow-wrap:anywhere}
.lumi-settings{display:flex;flex-direction:column;gap:12px}
.lumi-state{display:grid;place-items:center;padding:24px 12px}
.lumi-state-actions{display:flex;justify-content:center;gap:8px;margin-top:8px}
.lumi-state-copy{display:flex;flex-direction:column;align-items:center;gap:6px}
.lumi-badges{display:inline-flex;flex-wrap:wrap;justify-content:center;gap:4px}
.lumi-banner{display:flex;align-items:center;gap:8px;flex-shrink:0;padding:6px 16px;border-bottom:1px solid ${t.strokeSubtle};color:${t.textSecondary}}
.lumi-banner>span{flex:1;min-width:0}
.lumi-write-error{display:flex;flex-wrap:wrap;align-items:center;gap:8px;padding:6px 8px;border:1px solid ${t.danger};border-radius:4px;color:${t.danger}}
.lumi-home{display:flex;flex-direction:column;gap:8px}
.lumi-row-lead{border:1px solid ${t.strokeSubtle}}
.lumi-skeleton-count{height:14px;width:24px}
.lumi-loading{display:flex;flex-direction:column;gap:8px}
.lumi-skeleton{height:14px;width:100%}
.lumi-skeleton-short{width:40%}
.lumi-card{display:flex;flex-direction:column;gap:6px;width:100%;max-width:420px;margin:6px 0;padding:8px 10px;border:1px solid ${t.stroke};border-radius:6px;color:${t.text};font:inherit;font-size:13px;line-height:1.45;text-align:left}
.lumi-card-button{cursor:pointer}
.lumi-card-button:hover{border-color:${t.accent};background:${t.rowHover}}
.lumi-card-head{display:flex;align-items:center;gap:8px}
.lumi-card-fields{display:flex;flex-wrap:wrap;gap:4px 12px;color:${t.textSecondary}}
.lumi-card-error{flex-direction:row;align-items:center;gap:8px;color:${t.textSecondary}}
.lumi-card-message{flex:1;min-width:0;overflow-wrap:anywhere}
`
}
