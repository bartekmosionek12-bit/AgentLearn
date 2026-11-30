import React from 'react';

export function LocalModelInfo({model}) {
  if(!model) return null;
  return <section data-testid="local-model-info">
    <h3>Etap 6 · lokalny model</h3>
    <span className="draft">szkic - do weryfikacji</span>
    <p>{model.description}</p>
    <p><strong>Qwen2.5 0.5B · Q4_K_M · CPU</strong><br/>Wagi: {(model.size/1024/1024).toFixed(1)} MiB. Kontekst: 2048 tokenów. Limit serwera: 1 GiB RAM.</p>
    <p>ZIP zawiera opcjonalny profil modelu. W rozpakowanym katalogu pobierz wagi, a następnie uruchom scenariusze:</p>
    <pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>python runtime/download_model.py{'\n'}docker compose -f compose.yaml -f compose.model.yaml --profile model run --build --rm model-runner</pre>
    <p>Pobranie wag wymaga internetu. Wykonanie działa w sieci wewnętrznej, bez publikowania portu modelu. Wynik: <code>results/model-report.json</code>; decyzje gatewaya zobaczysz w lokalnym laboratorium.</p>
    <p>Scenariusze odczytu, zwrotów i zgody dotyczą szablonu „Laboratorium wykonania”. Własne zadanie uruchomisz przez <code>--actor</code> i <code>--prompt</code> zgodnie z README w ZIP.</p>
    <p>Raport oddziela poprawność propozycji od decyzji polityki. Błąd modelu zatrzymuje próbę; nie zastępujemy odpowiedzi symulatorem. Zgody udziela wyłącznie operator.</p>
    <details><summary>Pochodzenie modelu</summary><p>{model.repository}<br/>Rewizja: {model.revision}</p><p style={{overflowWrap:'anywhere'}}>SHA-256: {model.sha256}</p><p>Licencja: {model.license}. Kontrola SHA-256 przed uruchomieniem.</p>{model.sources.map(url=><p key={url}><a href={url} target="_blank" rel="noreferrer">{new URL(url).hostname}</a></p>)}</details>
  </section>;
}
