select
    cast(strftime(d, '%Y%m%d') as integer) as date_key,
    cast(d as date)                        as date_day,
    year(d)                                as year,
    month(d)                               as month,
    day(d)                                 as day,
    isodow(d)                              as iso_weekday,
    weekofyear(d)                          as iso_week
from (select unnest(generate_series(date '2024-01-01', date '2035-12-31', interval 1 day)) as d)
