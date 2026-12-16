#!/usr/bin/env python3
"""Référencement du site (Mattéo, 16/12/2026) : à relancer après chaque publication, sans dépendance.

Usage :
    python outils/referencement.py <dossier du site>

1. écrit la page « Plan du site » (plan-du-site/index.html, sur le modèle de revues/index.html : rubriques et
   10 dernières publications de chacune) ;
2. dans chaque page index.html : remplace le bloc <!-- referencement --> de <head> (canonical, description,
   Open Graph, et pour un brief ou une revue les données structurées NewsArticle) et ajoute au pied de page
   les liens de PIED qui manquent (Mentions légales, Plan du site) ;
3. écrit sitemap.xml (plan pour les moteurs de recherche, toutes les pages) et llms.txt (présentation pour les assistants IA).
Description d'une page : DESCRIPTIONS ci-dessous, sinon son chapeau (<p class="chapo">).
Date d'une page : <time datetime="AAAA-MM-JJ"> de la page, sinon la date de son dossier (briefs/AAAA-MM-JJ/).
"""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

URL = "https://nemeton-intl.fr/"
NOM = "Nemeton Intl."
DESCRIPTIONS = {
    "": "Nemeton Intl. publie un brief quotidien des marchés financiers, une revue hebdomadaire économique et "
        "financière et des articles de fond. Inscription gratuite.",
    "briefs/": "Le brief quotidien de Nemeton Intl. : l'essentiel de l'actualité des marchés, les chiffres de la "
               "séance et l'agenda du jour, chaque matin de semaine à 7h.",
    "revues/": "La revue hebdomadaire de Nemeton Intl. : le bilan de la semaine sur les marchés, l'économie, les "
               "banques centrales et nos cas d'investissement, chaque samedi à 7h.",
    "articles/": "Les articles de Nemeton Intl. : l'analyse de fond d'un thème, d'un secteur ou d'une société, "
                 "chaque mois.",
    "confidentialite/": "Politique de confidentialité de Nemeton Intl. : données collectées, finalités, durées de "
                        "conservation et droits des lecteurs.",
    "mentions-legales/": "Mentions légales du site nemeton-intl.fr : éditeur, directeur de la publication, hébergeur "
                         "et propriété intellectuelle.",
    "plan-du-site/": "Plan du site de Nemeton Intl. : toutes les pages, tous les briefs quotidiens et toutes les "
                     "revues hebdomadaires.",
}
PIED = [("mentions-legales/", "Mentions légales"), ("plan-du-site/", "Plan du site")]  # liens ajoutés au pied de page s'ils manquent
DERNIERS = 10  # publications par section dans la page Plan du site (Mattéo, 16/12/2026) ; sitemap.xml les liste toutes
SECTIONS = [("briefs/", "Brief quotidien"), ("revues/", "Revue hebdomadaire"), ("articles/", "Articles")]
DEBUT, FIN = "<!-- referencement : écrit par outils/referencement.py -->", "<!-- /referencement -->"


def texte(fragment: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def infos(site: Path, f: Path) -> dict:
    """Chemin, adresse, titre, description et date d'une page."""
    chemin = f.parent.relative_to(site).as_posix() + "/" if f.parent != site else ""
    page = f.read_text(encoding="utf-8")
    titre = texte(re.search(r"<title>(.*?)</title>", page, re.S).group(1))
    chapo = re.search(r'<p class="chapo">(.*?)</p>', page, re.S)
    temps = re.search(r'<time datetime="(\d{4}-\d{2}-\d{2})"', page)
    date = temps.group(1) if temps else (re.search(r"\d{4}-\d{2}-\d{2}", chemin) or [None])[0]
    return {"chemin": chemin, "url": URL + chemin, "titre": titre, "court": titre.removesuffix(f" · {NOM}"),
            "description": DESCRIPTIONS.get(chemin) or (texte(chapo.group(1)) if chapo else DESCRIPTIONS[""]),
            "date": date, "fichier": f}


def bloc(p: dict) -> str:
    a = lambda s: html.escape(s, quote=True)  # noqa: E731
    lignes = [DEBUT, f'<meta name="description" content="{a(p["description"])}">',
              f'<link rel="canonical" href="{p["url"]}">',
              f'<meta property="og:type" content="{"article" if p["date"] else "website"}">',
              f'<meta property="og:site_name" content="{NOM}">', '<meta property="og:locale" content="fr_FR">',
              f'<meta property="og:title" content="{a(p["court"])}">',
              f'<meta property="og:description" content="{a(p["description"])}">',
              f'<meta property="og:url" content="{p["url"]}">',
              f'<meta property="og:image" content="{URL}banniere.png">', '<meta name="twitter:card" content="summary">']
    if p["date"]:
        editeur = {"@type": "Organization", "name": NOM, "url": URL,
                   "logo": {"@type": "ImageObject", "url": URL + "logo.png"}}
        donnees = {"@context": "https://schema.org", "@type": "NewsArticle", "headline": p["court"][:110],
                   "description": p["description"], "datePublished": p["date"], "dateModified": p["date"],
                   "inLanguage": "fr", "mainEntityOfPage": p["url"], "image": [URL + "banniere.png"],
                   "author": editeur, "publisher": editeur}
        lignes.append('<script type="application/ld+json">' + json.dumps(donnees, ensure_ascii=False) + "</script>")
    return "\n".join(lignes + [FIN])


def baliser(p: dict) -> None:
    """Bloc de référencement dans <head> (remplacé, jamais dupliqué) et liens de PIED au pied de page."""
    f = p["fichier"]
    page = f.read_text(encoding="utf-8")
    page = re.sub(re.escape(DEBUT) + r".*?" + re.escape(FIN) + r"\n?", "", page, flags=re.S)
    page = page.replace("</head>", bloc(p) + "\n</head>", 1)
    haut = "../" * p["chemin"].count("/")
    pied = re.search(r'<p class="footer-liens">.*?</p>', page, re.S)
    if pied:
        ajout = "".join(f' | <a href="{haut}{c}">{t}</a>' for c, t in PIED if f'"{haut}{c}"' not in pied.group(0))
        page = page[:pied.end() - 4] + ajout + page[pied.end() - 4:]
    f.write_text(page, encoding="utf-8", newline="")


def plan(site: Path, pages: list[dict]) -> None:
    """Page lisible « Plan du site », mise en page reprise de revues/index.html (même profondeur)."""
    modele = (site / "revues" / "index.html").read_text(encoding="utf-8")
    debut, fin = modele.index("<h1>"), modele.index('<hr class="divider">')
    tete = re.sub(r"<title>.*?</title>", f"<title>Plan du site · {NOM}</title>", modele[:debut], count=1)
    tete = tete.replace(' aria-current="page"', "")
    lien = lambda p, titre: f'<li><a href="../{p["chemin"]}">{html.escape(titre)}</a></li>'  # noqa: E731
    par_chemin = {p["chemin"]: p for p in pages}
    h = ["<h1>Plan du site</h1>", "<h2>Pages</h2><ul>", lien(par_chemin[""], "À propos")]
    h += [lien(par_chemin[c], t) for c, t in SECTIONS if c in par_chemin]
    h += [lien(par_chemin[c], par_chemin[c]["court"]) for c in sorted(par_chemin)
          if c and c.count("/") == 1 and c not in dict(SECTIONS) and c != "plan-du-site/"]  # par ordre alphabétique
    h.append("</ul>")
    for section, titre in SECTIONS:
        dedans = sorted((p for p in pages if p["chemin"].startswith(section) and p["chemin"] != section),
                        key=lambda p: p["date"] or "", reverse=True)
        # nom de chaque publication tel que dans la liste de sa section (« Brief quotidien N°350 du 16/12/2026 »)
        liste = (site / section / "index.html").read_text(encoding="utf-8") if (site / section / "index.html").exists() else ""
        noms = {section + m[0]: texte(m[1] + " " + m[2]) for m in
                re.findall(r'<li><a href="([^"]+/)">(.*?)</a>\s*(?:<span>(.*?)</span>)?', liste)}
        h.append(f"<h2>{titre}</h2>")
        h += ["<ul>"] + [lien(p, noms.get(p["chemin"], p["court"])) for p in dedans[:DERNIERS]] + ["</ul>"] if dedans else \
            ["<p>Aucune publication pour le moment.</p>"]
    (site / "plan-du-site").mkdir(exist_ok=True)
    (site / "plan-du-site" / "index.html").write_text(tete + "\n".join(h) + "\n" + modele[fin:], encoding="utf-8",
                                                     newline="")


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    site = Path(sys.argv[1])
    trouver = lambda: [infos(site, f) for f in sorted(site.rglob("index.html"))  # noqa: E731
                       if not {".git", "outils"} & set(f.relative_to(site).parts)]
    plan(site, trouver())
    pages = trouver()
    for p in pages:
        baliser(p)

    # sitemap.xml : une page de liste prend la date de sa publication la plus récente
    xml = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for p in pages:
        date = p["date"] or max((q["date"] for q in pages if q["date"] and q["chemin"].startswith(p["chemin"])),
                                default=None)
        xml.append(f"<url><loc>{p['url']}</loc>" + (f"<lastmod>{date}</lastmod>" if date else "") + "</url>")
    (site / "sitemap.xml").write_text("\n".join(xml + ["</urlset>", ""]), encoding="utf-8", newline="")

    # llms.txt (https://llmstxt.org) : présentation du site pour les assistants IA
    llms = [f"# {NOM}", "", f"> {DESCRIPTIONS['']}", "",
            "Publications en français, à titre d'information uniquement, sans conseil en investissement.", ""]
    for section, titre in SECTIONS:
        dedans = sorted((p for p in pages if p["chemin"].startswith(section) and p["chemin"] != section),
                        key=lambda p: p["date"] or "", reverse=True)
        llms += [f"## {titre}", "", f"- [{titre}]({URL}{section}) : {DESCRIPTIONS[section]}"]
        llms += [f"- [{p['court']}]({p['url']})" for p in dedans] + [""]
    (site / "llms.txt").write_text("\n".join(llms), encoding="utf-8", newline="")
    print(f"Référencement : {len(pages)} pages balisées, sitemap.xml, llms.txt et plan-du-site/index.html écrits")


if __name__ == "__main__":
    main()
