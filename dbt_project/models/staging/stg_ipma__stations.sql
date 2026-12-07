-- Estações meteorológicas (GeoJSON: coordinates = [longitude, latitude]). Usa a recolha mais recente.
with latest as (
    select payload
    from {{ source('raw', 'ipma_payloads') }}
    where source = 'stations'
    qualify row_number() over (order by fetched_at desc) = 1
),

items as (
    select unnest(cast(coalesce(json_extract(payload, '$.features'), payload) as json[])) as item
    from latest
)

select
    cast(json_extract_string(item, '$.properties.idEstacao') as integer)  as station_id,
    json_extract_string(item, '$.properties.localEstacao')                as station_name,
    try_cast(json_extract_string(item, '$.geometry.coordinates[1]') as double) as latitude,
    try_cast(json_extract_string(item, '$.geometry.coordinates[0]') as double) as longitude
from items
