-- Para cada local, a estação mais próxima que tem observações de temperatura, se estiver perto o suficiente.
with observed as (
    select distinct station_id
    from {{ ref('fact_observation_hourly') }}
    where temperature_c is not null
),

pairs as (
    select
        l.location_id,
        s.station_id,
        {{ haversine_km('l.latitude', 'l.longitude', 's.latitude', 's.longitude') }} as distance_km
    from {{ ref('dim_location') }} l
    cross join {{ ref('dim_station') }} s
    inner join observed o on o.station_id = s.station_id
)

select location_id, station_id, round(distance_km, 2) as distance_km
from pairs
where distance_km <= {{ var('max_station_distance_km') }}
qualify row_number() over (partition by location_id order by distance_km) = 1
