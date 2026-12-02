
-- Table d'agrégation

drop table if exists sales_by_country;              -- supprime la table si elle existe déjà au déclenchement du create table

create table sales_by_country (
    country_code      text primary key,
    country_name      text not null,
    total_orders      integer not null,
    total_quantity    integer not null,
    total_revenue_gbp real not null,
    total_revenue_eur real not null
);