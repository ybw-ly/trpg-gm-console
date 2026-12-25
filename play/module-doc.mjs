// 模组文档 ModuleDoc v1：规则书 + 模组的统一数据结构（页面只是它的视图）。
export const MODULE_FORMAT = 'lantern-module.v1'

function collectAssetRefs(scenes, compositions) {
  const refs = new Set(), locationRefs = new Set()
  for (const s of scenes || []) {
    if (s.bg) refs.add(s.bg)
    if (s.track) refs.add(s.track)
    for (const o of s.objects || []) if (o.id) refs.add(o.id)
    if (s.node) locationRefs.add(s.node)
  }
  for (const c of compositions || []) {
    for (const l of c.layers || []) if (l.assetId) refs.add(l.assetId)
    if (c.renderedAssetId) refs.add(c.renderedAssetId)
  }
  return {assetRefs: [...refs], locationRefs: [...locationRefs]}
}

export function buildModuleDoc({table, map, mapRev, events, compositions}) {
  const scenes = table?.scenes || []
  const comps = compositions || []
  const {assetRefs, locationRefs} = collectAssetRefs(scenes, comps)
  return {
    format: MODULE_FORMAT,
    rulebookId: table?.rulebookId || table?.system || '',
    revision: table?.revision ?? 1,
    nodes: map || {title: '', nodes: [], edges: [], known: [], current: ''},
    mapRev: mapRev ?? 1,
    scenes,
    events: events || [],
    compositions: comps,
    assetRefs,
    locationRefs,
  }
}

export function moduleDocFromRead(read) {
  const table = read('theatre') || {}
  const nm = read('node-map') || {}
  const ev = read('events-list') || {}
  const comps = read('compositions') || []
  return buildModuleDoc({table, map: nm.map, mapRev: nm.rev, events: ev.items || [], compositions: comps})
}
