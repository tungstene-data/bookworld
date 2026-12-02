
-- chargement des 3 tables de la base de données

select *
from category_rules
;

select *
from channels
;

select *
from countries
;

-- requêtes avec filtrage
-- ne prendre que les catégories actives de livres 

select *
from category_rules
where is_active = 1 

-- ne prendre que les pays actifs d'Europe

select *
from countries
where region = "Europe" and is_active = 1

-- table triée, colonnes restreintes, marge encadrée et filtrage multiples

select category_name, margin_rate, is_active, strategic_flag
from category_rules
where (strategic_flag = 1 or is_active = 1) and margin_rate between 0.29 and 0.32
order by 2 DESC
;


-- requête enrichissant le pipeline
-- jointure des tables category_rules et channels
---------- (perte de AFF sans categorie associée)

select *
from category_rules as cr
    left join channels as ch
    on cr.default_channel_code = ch.channel_code
;
