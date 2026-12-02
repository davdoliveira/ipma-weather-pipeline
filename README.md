# IPMA Weather Pipeline

[![CI](https://github.com/davdoliveira/ipma-weather-pipeline/actions/workflows/ci.yml/badge.svg)](https://github.com/davdoliveira/ipma-weather-pipeline/actions/workflows/ci.yml)

Pipeline de dados de ponta a ponta sobre a **previsão do tempo em Portugal**: recolhe a previsão diária da API aberta do [IPMA](https://www.ipma.pt), guarda as respostas originais, transforma-as com **dbt** num modelo em estrela (Kimball) e valida a qualidade dos dados com testes automáticos.

Projeto pessoal, feito para aprender e demonstrar engenharia de dados moderna: ELT, modelação dimensional, testes de dados, Docker e CI.

## Porquê guardar todas as previsões

O IPMA atualiza a previsão várias vezes por dia. Em vez de ficar só com a última, a pipeline guarda **cada instantâneo** (`data_update`). Isso permite perguntas que uma tabela "só com a última previsão" não responde:

- Como muda a previsão para o mesmo dia à medida que ele se aproxima (`horizon_days`)?
- Quanto varia a temperatura máxima prevista com 5 dias de antecedência face a 1 dia?

## Arquitetura

```mermaid
flowchart LR
    API[(API aberta do IPMA)] -->|HTTP, com retries| ING[ipma_pipeline ingest<br/>Python]
    ING -->|JSON original, append-only| RAW[(raw.ipma_payloads<br/>DuckDB)]
    RAW --> STG[dbt staging<br/>extrai, converte tipos,<br/>trata -99 e duplicados]
    STG --> MART[dbt marts<br/>dim_location, dim_weather_type,<br/>dim_date, fact_forecast_daily]
    TESTS{{21 testes de dados dbt<br/>unicidade, nulos, chaves,<br/>intervalos}} -.-> STG
    TESTS -.-> MART
    MART --> Q[ipma_pipeline query<br/>SQL de leitura]
```

## Modelo de dados

```mermaid
erDiagram
    dim_location ||--o{ fact_forecast_daily : "location_id"
    dim_weather_type ||--o{ fact_forecast_daily : "weather_type_id"
    dim_date ||--o{ fact_forecast_daily : "date_key"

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
```

**Grain do facto:** um local × um dia previsto × um instantâneo da previsão.

## Como correr

### Com Docker (recomendado)

Requer o [Docker Desktop](https://www.docker.com/products/docker-desktop/).

```bash
git clone https://github.com/davdoliveira/ipma-weather-pipeline.git
cd ipma-weather-pipeline
docker compose up --build
```

Isto recolhe a previsão dos locais definidos em `IPMA_CITIES` (`docker-compose.yml`), constrói os modelos e corre os testes de dados. A base fica em `./data/ipma.duckdb`.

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
python -m ipma_pipeline run --cities "Coimbra,Lisboa,Faro"
```

## Testes

```bash
pytest
```

- **Unitários:** cliente HTTP (retries, JSON inválido), resolução de nomes para IDs (acentos, maiúsculas), ingestão (guarda o JSON intacto, uma falha num local não pára os outros).
- **Ponta a ponta:** ingestão com *fixtures* + `dbt build` a sério sobre DuckDB, a verificar que valores `-99` viram `NULL`, que correr duas vezes **não duplica** factos e que um novo instantâneo **acrescenta histórico**.
- **Qualidade de dados (dbt):** unicidade, não nulos, integridade referencial entre facto e dimensões, e regras de negócio (mínima ≤ máxima, probabilidade entre 0 e 100, previsão nunca anterior à atualização).

O workflow `.github/workflows/ci.yml` corre tudo em Python 3.11 e 3.12 e constrói a imagem Docker.

## Decisões técnicas

- **ELT, não ETL:** guarda-se o JSON original (`raw`) e transforma-se em SQL. Se o IPMA mudar o formato, só se altera o SQL do `staging`, sem perder dados já recolhidos.
- **DuckDB:** base analítica num único ficheiro, sem servidor, ideal para este volume. O dbt é portável: trocar para PostgreSQL implica mudar o adaptador e pouco SQL.
- **Append-only + deduplicação no dbt:** a ingestão é simples e repetível; a idempotência garante-se no modelo (`row_number` por local, dia e instantâneo).
- **Um local a falhar não pára a recolha dos outros**, mas o processo termina com erro para que um agendador o detete.
- **Só dados abertos documentados** da API do IPMA.

## Limitações

- As *fixtures* de teste foram escritas à mão a seguir o formato documentado da API aberta; apenas a lista de locais usa entradas reais. Se um campo tiver outro nome em dados reais, ajusta-se nos modelos `staging`.
- Não há agendamento: a recolha corre quando a executas. Um orquestrador (Prefect ou Airflow) é um passo futuro.
- Só previsão diária por local. As observações das estações e um dashboard ainda não estão incluídos.
- A base é local (DuckDB). Não há cloud nem monitorização.

## Dados

Dados © [IPMA](https://www.ipma.pt) (Instituto Português do Mar e da Atmosfera), obtidos pela [API aberta](https://api.ipma.pt/open-data). Projeto pessoal, sem qualquer ligação ao IPMA. O aviso legal do IPMA permite o uso gratuito da informação para fins não lucrativos, com referência à fonte.
