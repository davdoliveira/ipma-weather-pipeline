# Fixtures

- `locations.json`: **entradas reais** da lista de locais do IPMA (copiadas do projeto `tempo-pt`),
  embrulhadas no envelope `{"owner", "country", "data"}` escrito à mão.
- `weather_types.json`, `forecast_*.json`: **escritos à mão**, a seguir o formato da API aberta
  do IPMA (https://api.ipma.pt/open-data). Os valores são inventados e servem só para testar o código.

Quando correres a pipeline pela primeira vez com dados reais, compara o JSON em `raw.ipma_payloads`
com estas fixtures. Se algum campo tiver outro nome, só é preciso ajustar os modelos `staging` do dbt.
