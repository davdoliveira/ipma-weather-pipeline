-- Previsão diária por local. Cada recolha traz vários dias; cada "dataUpdate" é um instantâneo.
with raw as (
    select fetched_at, resource_key, payload
    from {{ source('raw', 'ipma_payloads') }}
    where source = 'forecast_daily'
),

items as (
    select
        fetched_at,
        resource_key,
        payload,
        unnest(cast(json_extract(payload, '$.data') as json[])) as item
    from raw
),

typed as (
    select
        coalesce(
            try_cast(json_extract_string(payload, '$.globalIdLocal') as integer),
            try_cast(regexp_extract(resource_key, '(\d+)\.json$', 1) as integer)
        )                                                                    as location_id,
        try_cast(json_extract_string(item, '$.forecastDate') as date)       as forecast_date,
        try_cast(json_extract_string(payload, '$.dataUpdate') as timestamp) as data_update,
        {{ missing_to_null("json_extract_string(item, '$.tMin')") }}         as t_min,
        {{ missing_to_null("json_extract_string(item, '$.tMax')") }}         as t_max,
        -- o campo real chama-se "precipitaProb" (confirmado em dados reais); "precipProb" fica como alternativa
        {{ missing_to_null("coalesce(json_extract_string(item, '$.precipitaProb'), json_extract_string(item, '$.precipProb'))") }} as precip_prob_pct,
        json_extract_string(item, '$.predWindDir')                           as wind_direction,
        try_cast(json_extract_string(item, '$.classWindSpeed') as integer)  as wind_class,
        try_cast(json_extract_string(item, '$.idWeatherType') as integer)   as weather_type_id,
        fetched_at
    from items
)

select * from typed
-- a mesma previsão pode ter sido recolhida mais do que uma vez: fica a recolha mais recente
qualify row_number() over (
    partition by location_id, forecast_date, data_update
    order by fetched_at desc
) = 1
