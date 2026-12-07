# IPMA Weather Pipeline

[![CI](https://github.com/davdoliveira/ipma-weather-pipeline/actions/workflows/ci.yml/badge.svg)](https://github.com/davdoliveira/ipma-weather-pipeline/actions/workflows/ci.yml)

Pipeline de dados de ponta a ponta sobre a **previsão do tempo em Portugal**: recolhe a previsão diária e as observações das estações da API aberta do [IPMA](https://www.ipma.pt), guarda as respostas originais, transforma-as com **dbt** num modelo em estrela (Kimball) e valida a qualidade dos dados com testes automáticos. Compara a previsão com o que as estações realmente mediram.

Projeto pessoal, feito para aprender e demonstrar engenharia de dados moderna: ELT, modelação dimensional, testes de dados, Docker e CI.

## Porquê guardar todas as previsões

O IPMA atualiza a previsão várias vezes por dia. Em vez de ficar só com a última, a pipeline guarda **cada instantâneo** (`data_update`). Isso permite perguntas que uma tabela "só com a última previsão" não responde:

- Como muda a previsão para o mesmo dia à medida que ele se aproxima (`horizon_days`)?
- Quanto varia a temperatura máxima prevista com 5 dias de antecedência face a 1 dia?
- **Quão certa foi a previsão?** Compara-se com a temperatura medida pela estação mais próxima (`fact_forecast_error`).

## Arquitetura

```mermaid
flowchart LR
    CRON([GitHub Actions<br/>2x por dia]) --> ING
    API[(API aberta do IPMA<br/>previsões + observações)] -->|HTTP, com retries| ING[ipma_pipeline ingest<br/>Python<br/>observações: só as estações<br/>mais próximas das cidades]
    ING -->|1 linha JSON por resposta| ARQ[(data/raw/AAAA-MM-DD.jsonl<br/>no Git: fonte de verdade)]
    ARQ -->|load, idempotente| RAW[(raw.ipma_payloads<br/>DuckDB, descartável)]
    RAW --> STG[dbt staging<br/>extrai, converte tipos,<br/>trata -99 e duplicados]
    STG --> MART[dbt marts<br/>dim_location, dim_weather_type, dim_date,<br/>dim_station, fact_forecast_daily,<br/>fact_observation_hourly,<br/>fact_forecast_error]
    TESTS{{35 testes de dados dbt<br/>unicidade, nulos, chaves,<br/>intervalos}} -.-> STG
    TESTS -.-> MART
    MART --> Q[ipma_pipeline query<br/>SQL de leitura]
```

## Modelo de dados

```mermaid
erDiagram
    dim_location ||--o{ fact_forecast_daily : "location_id"
    dim_weather_type ||--o{ fact_forecast_daily : "weather_type_id"
    dim_date ||--o{ fact_forecast_daily : "date_key"
    dim_station ||--o{ fact_observation_hourly : "station_id"
    dim_location ||--o| bridge_location_station : "estação mais próxima"
    dim_station ||--o{ bridge_location_station : "station_id"

    dim_location {
        int location_id PK
        string location_name
        int district_id
        double latitude
        double longitude
    }
    dim_weather_type {
        int weather_type_id PK
        string description_pt
        string description_en
    }
    dim_date {
        int date_key PK
        date date_day
        int year
        int month
        int iso_weekday
    }
    fact_forecast_daily {
        int location_id FK
        date forecast_date
        timestamp data_update
        int date_key FK
        int weather_type_id FK
        double t_min
        double t_max
        double precip_prob_pct
        int horizon_days
    }
    dim_station {
        int station_id PK
        string station_name
        double latitude
        double longitude
    }
    fact_observation_hourly {
        int station_id FK
        timestamp observed_at
        double temperature_c
        double humidity_pct
        double precip_mm
    }
    bridge_location_station {
        int location_id PK
        int station_id FK
        double distance_km
    }
```

**Grain de `fact_forecast_daily`:** um local × um dia previsto × um instantâneo da previsão.
**Grain de `fact_observation_hourly`:** uma estação × uma hora.
`fact_forecast_error` junta as duas (via `bridge_location_station`, a estação mais próxima de cada local, até 30 km) para os dias completos.

## Como correr

### Com Docker (recomendado)

Requer o [Docker Desktop](https://www.docker.com/products/docker-desktop/).

```bash
git clone https://github.com/davdoliveira/ipma-weather-pipeline.git
cd ipma-weather-pipeline
docker compose up --build
```

Isto recolhe a previsão dos locais definidos em `IPMA_CITIES` (`docker-compose.yml`: Coimbra, Lisboa, Porto e Faro), guarda as respostas em `./data/raw`, constrói os modelos e corre os testes de dados. A base fica em `./data/ipma.duckdb`.

Para ver os dados:

```bash
docker compose run --rm pipeline query "select l.location_name, f.forecast_date, f.t_min, f.t_max, f.precip_prob_pct from main_marts.fact_forecast_daily f join main_marts.dim_location l using (location_id) order by 1, 2 limit 15"
```

Executa de novo quando quiseres: a ingestão acrescenta recolhas novas e o dbt elimina duplicados.

### Sem Docker

```bash
python -m venv .venv
.venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python -m ipma_pipeline run --cities "Coimbra,Lisboa,Faro" --archive-dir data/raw
```

## Medir a exatidão da previsão

O IPMA só devolve as observações das **últimas 24 horas** (~1 MB, todas as estações). Por isso a recolha guarda, em cada execução, as observações das **3 estações mais próximas de cada cidade**; a lista completa de estações é arquivada sem alterações. Assim o histórico não se perde e o arquivo no Git cresce pouco.

```bash
python -m ipma_pipeline query "select horizon_days, count(*) as n, round(avg(t_max_error), 2) as vies_tmax, round(avg(abs(t_max_error)), 2) as erro_abs_medio from main_marts.fact_forecast_error group by 1 order by 1"
```

Resultado: para cada antecedência (`horizon_days`), o enviesamento e o erro absoluto médio da temperatura máxima prevista. Só contam dias completos (pelo menos 20 leituras horárias).

## Recolha automática

O workflow [`collect.yml`](.github/workflows/collect.yml) corre **duas vezes por dia** (07:30 e 19:30 UTC) e também à mão (*Actions > Collect > Run workflow*):

1. recolhe a previsão das 4 cidades e acrescenta-a a `data/raw/AAAA-MM-DD.jsonl`;
2. faz *commit* do ficheiro no repositório (técnica conhecida como *git scraping*);
3. reconstrói uma base DuckDB a partir de todo o arquivo e corre o `dbt build`. Se o IPMA mudar o formato, o job falha, mas os dados crus já ficaram guardados.

O arquivo em ficheiros é a fonte de verdade e o DuckDB é **descartável**: para reconstruir tudo localmente,

```bash
git pull
python -m ipma_pipeline load        # arquivo -> camada raw
python -m ipma_pipeline transform   # dbt: modelos + testes
```

Cada resposta pesa poucos KB, por isso o arquivo cresce na ordem de MB por ano.

## Testes

```bash
pytest
```

- **Unitários:** cliente HTTP (retries, JSON inválido), resolução de nomes para IDs (acentos, maiúsculas), ingestão (guarda o JSON intacto, uma falha num local não pára os outros) arquivo (referências uma vez por dia, `load` idempotente) e escolha de estações (distância, ordem lon/lat do GeoJSON, filtragem).
- **Ponta a ponta:** ingestão com *fixtures* + `dbt build` a sério sobre DuckDB, a verificar que valores `-99` viram `NULL`, que correr duas vezes **não duplica** factos que um novo instantâneo **acrescenta histórico** e que **reconstruir a base a partir do arquivo dá o mesmo resultado**.
- **Dados reais:** um teste corre o dbt sobre uma recolha real da API (`tests/fixtures/real/`). Apanhou uma falha que as fixtures inventadas escondiam: o campo é `precipitaProb`, não `precipProb`, e a coluna ficava toda `NULL` sem dar erro. Por isso há também um teste dbt que falha se uma medida estiver `NULL` em todas as linhas.
- **Qualidade de dados (dbt):** unicidade, não nulos, integridade referencial entre facto e dimensões, e regras de negócio (mínima ≤ máxima, probabilidade entre 0 e 100, previsão nunca anterior à atualização).

O workflow `.github/workflows/ci.yml` corre tudo em Python 3.11 e 3.12 e constrói a imagem Docker.

## Decisões técnicas

- **ELT, não ETL:** guarda-se o JSON original (`raw`) e transforma-se em SQL. Se o IPMA mudar o formato, só se altera o SQL do `staging`, sem perder dados já recolhidos.
- **DuckDB:** base analítica num único ficheiro, sem servidor, ideal para este volume. O dbt é portável: trocar para PostgreSQL implica mudar o adaptador e pouco SQL.
- **Arquivo em ficheiros + base descartável:** os executores do GitHub Actions perdem o disco no fim, por isso o histórico vive no Git e o DuckDB reconstrói-se com `load`.
- **Append-only + deduplicação no dbt:** a ingestão é simples e repetível; a idempotência garante-se no modelo (`row_number` por local, dia e instantâneo).
- **Um local a falhar não pára a recolha dos outros**, mas o processo termina com erro para que um agendador o detete.
- **Só dados abertos documentados** da API do IPMA.

## Limitações

- As observações e a previsão de teste que não vêm de `tests/fixtures/real/` foram escritas à mão a seguir o formato real; os valores são inventados.
- A comparação previsão/observado assume que as horas das observações estão em **UTC** (a confirmar na documentação do IPMA) e que o dia previsto é o dia civil. No horário de verão pode haver 1 hora de desfasamento.
- O erro é medido numa **única estação** por cidade (a mais próxima com dados). Estações em aeródromos ou fora da cidade podem diferir do centro urbano.
- Só se comparam temperaturas mínima e máxima; probabilidade de precipitação e vento ainda não.
- O agendamento depende do GitHub Actions: as execuções `schedule` podem atrasar-se e o GitHub desativa-as após 60 dias sem atividade no repositório (convém confirmar no separador *Actions*).
- Como a janela de observações é de 24 h, falhas de recolha com mais de um dia deixam **buracos permanentes** nas observações.
- Os *commits* automáticos aparecem no histórico do `main`.
- Sem dashboard, sem orquestrador dedicado (Prefect/Airflow), sem cloud nem monitorização.

## Dados

Dados © [IPMA](https://www.ipma.pt) (Instituto Português do Mar e da Atmosfera), obtidos pela [API aberta](https://api.ipma.pt/open-data). Projeto pessoal, sem qualquer ligação ao IPMA. O aviso legal do IPMA permite o uso gratuito da informação para fins não lucrativos, com referência à fonte.
