import os
import pandas as pd
import sqlite3
import requests
from bs4 import BeautifulSoup



def extraire_csv(chemin):
    try:
        df_bwcsv = pd.read_csv(chemin)

    except FileNotFoundError as e:
        raise ValueError("Fichier CSV introuvable") from e

    except pd.errors.EmptyDataError as e:
        raise ValueError("Fichier CS V vide") from e

    return df_bwcsv




def extraire_db(chemin):
    if not os.path.exists(chemin):
        raise ValueError("Base de données introuvable")
    conn = None                                                                                         # démarre avec une variable vide pour éviter des plantages du code

    try : 
        conn = sqlite3.connect(chemin)
        df_bwbd_ch = pd.read_sql("select * from channels", conn)
        df_bwbd_co = pd.read_sql("select * from countries", conn)
        df_bwbd_cr = pd.read_sql("select * from category_rules", conn) 
    except sqlite3.OperationalError as e:
        raise ValueError("Lecture de la base impossible") from e
    finally:
        if conn is not None:                                                                            # si la db a changée conn, donc pas d'erreur, clore la connexion
            conn.close()
   
   # prise en compte Netherlands absente de la base référence
    nl = pd.DataFrame([{"country_code": "NL", "country_name": "Netherlands"}])                          # créer une variable comportant les données manquantes pertinentes (les colonnes dont on aura besoin)
    df_bwbd_co_nl = pd.concat([df_bwbd_co[["country_code", "country_name"]], nl], ignore_index=True)    # ajoute les données à l'import de la table countries
    

    return df_bwbd_ch, df_bwbd_co_nl, df_bwbd_cr




def scraper_livres(url_bw):
    try : 
        reponse_page = requests.get(url_bw, timeout = 10)
        reponse_page.raise_for_status()
    except requests.exceptions.RequestException as e:
        raise ValueError("Scraping impossible, page non récupérée") from e

    reponse_page.encoding = "utf-8"
    html_content = reponse_page.text
    soup = BeautifulSoup(html_content, "html.parser")

    livres = []
    for livre in soup.find_all("article", class_="product_pod"):
        livres.append({
            "book_name" : livre.find("h3").find("a")["title"],                          # titre dans la balise h3 puis a, élément title <h3> <a href="..." title="..."
            "price" : livre.find("p", class_="price_color").get_text(strip=True),       # prix après la balise <p class="price_color">
            "rating" : livre.find("p", class_="star-rating")["class"][1],               # note en format texte, dans  <p class="star-rating la_note_en_texte">
            "availability": livre.find("p", class_="instock").get_text(strip=True)      # statut stock après la balise <p class="instock availability">  le_statut_du_stock 
                })

    df_livres = pd.DataFrame(livres)
    if len(df_livres) == 0 :                                                            # df vide
        raise ValueError("Extraction vide : la page a peut-être changé")
    
    df_livres["price"] = df_livres["price"].str.replace("£","")                         # nettoyage du prix
    try:
        df_livres["price"] = df_livres["price"].astype(float)                           # transforme le prix en nombre décimal
    except ValueError as e :                                                            # gére une erreur d'application d'une conversion en float d'autre chose qu'un nombre
        raise ValueError("Prix non convertible en nombre décimal") from e               # fin du run, erreur e
    
    dict_rating = {"One" : 1,"Two" : 2,"Three" : 3,"Four" : 4,"Five" : 5}
    df_livres["rating"] = df_livres["rating"].map(dict_rating)
    df_livres["availability"] = df_livres["availability"].str.contains("In stock", na=False)
    
    return df_livres




def api_taux(url_taux, df_livres):
    try : 
        reponse_taux = requests.get(url_taux, timeout = 10)             # envoi une requête au serveur du site pour récupérer le contenu de la page HTML + sécurité temps maxi
        reponse_taux.raise_for_status()                                 # lève une erreur si 404, 500...
        taux = reponse_taux.json()["rate"]                              # récupère le taux de conversion
        if taux <= 0 :                                                  # contrôle d'un taux de change cohérent
            raise ValueError("Taux de change invalide")
    except requests.exceptions.RequestException as e:
        raise ValueError("Requête API pour trouver la paire pounds/euros n'aboutit pas, informations non récupérées") from e         # erreur e, fin du run
    except KeyError as e:
        raise ValueError("Clé \"rate\" absente de la réponse API") from e


    df_livres["price_eur"] = (df_livres["price"] * taux).round(2)
    df_livres = df_livres.rename(columns={"price": "price_gbp"})

    return df_livres, taux



def construction_agr (df_bwcsv, df_bwbd_co_nl, df_livres, taux):
    # jointures
    df_temp = df_bwcsv.merge(df_bwbd_co_nl[["country_code", "country_name"]], on="country_code", how = "left")              # jonction table des ventes avec la correspondance de nom des pays (NL inclus)
    df_temp = df_temp.merge(df_livres[["book_name","price_gbp","price_eur"]], on="book_name", how="left")                   # jonction avec la liste des livres et leur prix
    if df_temp["price_gbp"].isna().any() or df_temp["price_eur"].isna().any() or df_temp["country_name"].isna().any() :
        raise ValueError("Jointure incomplète : prix ou pays manquant")
    df_temp = df_temp.drop(columns=["customer_first_name", "customer_last_name"], errors="ignore")                          # les noms et prénoms ne sont pas conservés (RGPD art 5 §1.c)

    # revenues
    df_temp["revenue_gbp"] = df_temp["quantity"] * df_temp["price_gbp"] * (1 - df_temp["discount_rate"])                    # application de discount_rate, ne dépendant pas du pays (donc pas de manque pour NL)
    df_temp["revenue_eur"] = df_temp["revenue_gbp"] * taux                                                                  # recalcul à partir de revenue_gbp pour éviter un arrondi supplémentaire

    # agrégation
    sales_by_country = df_temp.groupby(["country_code", "country_name"]).agg(
               total_orders=("order_id","nunique"),
               total_quantity=("quantity","sum"),
               total_revenue_gbp=("revenue_gbp","sum"),
               total_revenue_eur=("revenue_eur","sum")).reset_index()
    sales_by_country[["total_revenue_gbp", "total_revenue_eur"]] = sales_by_country[["total_revenue_gbp", "total_revenue_eur"]].round(2)
    if len(df_bwcsv) != sales_by_country["total_orders"].sum() :
        raise ValueError("Le total_orders ne correspondant pas au nombre de ligne du csv")

    return sales_by_country

def ecriture_base_finale(sales_by_country,chemin_db):
    # table sql dans la base finale
    conn = None
    try :
        conn = sqlite3.connect(chemin_db)                                                           # ouvre la connexion sur utilise le chemin prédéterminé en 0.2, sur le fichier bookworld_final.db (et le créer vide si inexistant)
        with open("schema_final.sql", encoding="utf-8") as f:                                       # création des tables, à partir de schema_final.sql
            conn.executescript(f.read())                                                            # ouvre et execute dans l'ordre l'ensemble des requêtes dans schema_final
        sales_by_country.to_sql("sales_by_country", conn, if_exists="append", index=False)          # remplissage de la db avec le df, avec l'ajout à une table (elle est vide)
        conn.commit()                                                                               # enregistre dans le fichier db --> le final !
    except sqlite3.Error as e:
        if conn is not None :                                                                       # si conn <> None, il est donc 
            conn.rollback()                                                                         # annule l'écriture en partie faite si plantage
        raise ValueError("Écriture dans la base finale impossible") from e   
    finally:
        if conn is not None :                                                                       # si conn <> None, il est donc 
            conn.close()

    return

if __name__ == "__main__":

    dossier_sources = "sources"
    source_csv = os.path.join(dossier_sources, "base_de_donnees_bookworld.csv")         # fichier à fournir, assemble les deux parties du chemin vers le fichier / pour Windows, \ pour mac
    source_db = os.path.join(dossier_sources, "bookworld_reference.db")
    url_bw =  "https://books.toscrape.com/"
    url_taux =  "https://api.frankfurter.dev/v2/rate/gbp/eur"

    dossier_data = "data"
    os.makedirs(dossier_data, exist_ok=True)
    bw_final_db = os.path.join(dossier_data, "bookworld_final.db")



    df_bwcsv = extraire_csv(source_csv)
    print(df_bwcsv.shape)                                                           # (240, 10) attendu
    
    df_bwbd_ch, df_bwbd_co_nl, df_bwbd_cr = extraire_db(source_db)
    print(df_bwbd_ch.shape, df_bwbd_co_nl.shape, df_bwbd_cr.shape)                  # (4, 5) (11, 2) (10, 5) attendus
    
    df_livres = scraper_livres(url_bw)
    print(df_livres.shape)                                                          # (20, 4) attendu

    df_livres, taux = api_taux(url_taux, df_livres)
    print(df_livres.shape)                                                          # (20,5) attendu

    sales_by_country = construction_agr(df_bwcsv, df_bwbd_co_nl, df_livres, taux)
    print (sales_by_country.shape)                                                  # (8,6) attendu

    ecriture_base_finale(sales_by_country, bw_final_db)



