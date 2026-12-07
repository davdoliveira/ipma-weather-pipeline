# Fixtures

- `real/2026-12-02.jsonl`: **dados reais** recolhidos pelo workflow `collect` (lista completa de locais,
  tipos de tempo e previsão de 4 cidades). Serve de teste de regressão contra o formato verdadeiro da API.
- `locations.json`: entradas reais da lista de locais do IPMA (do projeto `tempo-pt`), com envelope escrito à mão.
- `stations.json`, `observations.json`: **formato real** (confirmado com a API), valores escritos à mão; 3 estações reais
  (Olhão, Tavira, Ponte de Sôr) e 2 inventadas (ids 9000001 e 9000002) junto a Coimbra e Lisboa.
- `weather_types.json`, `forecast_*.json`: **escritos à mão**, com os nomes de campos confirmados nos dados reais.
  Os valores são inventados e permitem testar casos precisos (ex.: `-99`, vários instantâneos).

Lição: a primeira versão destas fixtures usava `precipProb` (de memória) e o campo real é `precipitaProb`.
Os testes passavam e a coluna ficava 100 % NULL. Por isso existe o teste `assert_no_measure_entirely_null`
e o teste com dados reais.
