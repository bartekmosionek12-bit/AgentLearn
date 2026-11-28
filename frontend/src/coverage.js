export function coverageRows(report,catalog,framework) {
  return catalog.frameworks[framework].ids.map(id=>{
    const rules=Object.values(catalog.risks).filter(r=>r.owasp[framework].includes(`${id}:${catalog.frameworks[framework].edition}`));
    const findings=report.findings.filter(f=>f.owasp[framework].includes(`${id}:${catalog.frameworks[framework].edition}`));
    const protectedCount=findings.filter(f=>f.status!=='open').length;
    const status=!findings.length?'unassessed':findings.every(f=>f.status==='mitigated')?'covered':protectedCount?'partial':'missing';
    return {id,rules:rules.length,findings:findings.length,status};
  });
}
