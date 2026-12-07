{{ config(severity='warn') }}
-- Um erro de previsão acima de 15 graus quase de certeza vem de um problema nos dados
-- (estação errada, hora em fuso diferente), não de uma previsão má. É um aviso, não um erro.
select * from {{ ref('fact_forecast_error') }}
where abs(t_max_error) > 15 or abs(t_min_error) > 15
