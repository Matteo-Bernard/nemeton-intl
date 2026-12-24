#!/usr/bin/env python3
"""Publication d'une valorisation de société dans la section Articles (Mattéo, 24/12/2026).

Usage, à la racine du site :
    pip install pypdf
    python <gabarit>/rapport.py <dossier de la valorisation>                          # PDF, et version web dans _build/
    python outils/publier_valorisation.py <dossier de la valorisation> --controle     # contrôle seul, rien n'est écrit
    python outils/publier_valorisation.py <dossier de la valorisation> [--publie "AAAA-MM-JJ HH:MM"]

Le dossier contient rapport.json, Valorisation_<Société>_<date>.pdf et _build/rapport.html, écrit avec le PDF par le gabarit du
dépôt financial_valorisation. Comme pour la Revue, la page donne l'étude entière, tirée du même gabarit que le PDF. Le PDF est
publié seul (Mattéo, 24/12/2026) ; il ne renvoie donc à aucun classeur. --avec-classeur publie aussi le .xlsx du même nom. Le script :
1. contrôle les fichiers : le dépôt est public, un fichier poussé, même sur une branche, est déjà diffusé. Une FAUTE
   interdit la publication ; elle se corrige dans la valorisation, pas ici ;
2. écrit articles/valorisation-<société>-<date>/ : la page, ses graphiques et le PDF. Mise en page : feuille de style de la
   dernière revue publiée, complétée par outils/valorisation_web.css ;
3. ajoute, ou remplace, la ligne de l'étude dans articles/index.html, puis relance outils/referencement.py.
Aucun chiffre n'est calculé : la page reprend ceux du rapport, et le contrôle vérifie qu'ils figurent dans le PDF.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import shutil
import subprocess
import sys
import unicodedata
import zipfile
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

SITE = Path(__file__).resolve().parent.parent
VIDE = "<p>Aucune publication pour le moment.</p>"
TAILLE_MAX = 25  # Mo par fichier
CLOTURES_MAX = 300  # nombre de dates quotidiennes au-delà duquel une feuille est tenue pour un historique de marché
# Ce qui n'a de sens que dans le projet, ou contredit une publication
INTERDITS = {
    "consigne de relecture avant diffusion": r"avant toute diffusion",
    "chemin de fichier interne": r"(?:/mnt/|/home/|/tmp/|~/|(?<![\w/.:-])(?:tests|sources)/\w)",
    "mention interne": r"scripts? (?:de Mattéo|du projet)|kit du projet|dossier de la valorisation",
    "texte à compléter": r"à compléter|\bTODO\b|\bXXX\b",
}
MOIS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()


# --- Texte ---------------------------------------------------------------------------------------------------------
def nombres(s: str) -> set[str]:
    return {x.rstrip(".,").replace(",", "") for x in re.findall(r"(?<![\w.])\d[\d,.]*", s)}


def texte_seul(page: str) -> str:
    """Texte d'une page HTML. Les balises placées dans une phrase disparaissent sans laisser d'espace."""
    page = re.sub(r"</?(?:strong|em|u|sup|a|span|time)\b[^>]*>", "", page)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", page)).split())


def slug(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


# --- Contrôles -----------------------------------------------------------------------------------------------------
def feuilles(classeur: Path) -> tuple[dict[str, dict], list[str], str]:
    """Textes et nombre de dates quotidiennes de chaque feuille, anomalies de structure, propriétés du classeur."""
    fautes, sortie = [], {}
    clair = lambda x: html.unescape(re.sub(r"<[^>]+>", "", x))  # noqa: E731
    with zipfile.ZipFile(classeur) as z:
        noms = z.namelist()
        lire = lambda n: z.read(n).decode("utf-8") if n in noms else ""  # noqa: E731
        communs = [clair("".join(re.findall(r"<t\b[^>]*>(.*?)</t>", si, re.S)))
                   for si in re.findall(r"<si>(.*?)</si>", lire("xl/sharedStrings.xml"), re.S)]
        if any("externalLink" in n for n in noms):
            fautes.append("Excel : liaison vers un classeur externe")
        if any(re.search(r"comments", n, re.I) for n in noms):
            fautes.append("Excel : commentaires de cellule")
        cibles = {re.search(r'\bId="([^"]+)"', r)[1]: re.search(r'\bTarget="([^"]+)"', r)[1]
                  for r in re.findall(r"<Relationship\b[^>]*>", lire("xl/_rels/workbook.xml.rels"))}
        for balise in re.findall(r"<sheet\b[^>]*>", lire("xl/workbook.xml")):
            nom = html.unescape(re.search(r'name="([^"]*)"', balise)[1])
            if re.search(r'state="(?:very)?hidden"', balise, re.I):
                fautes.append(f"Excel : feuille masquée « {nom} »")
            cible = cibles[re.search(r'r:id="([^"]+)"', balise)[1]].lstrip("/")
            xml = lire(cible if cible.startswith("xl/") else "xl/" + cible)
            textes, dates = [], 0
            for attributs, corps in re.findall(r"<c\b([^>]*?)>(.*?)</c>", xml, re.S):
                v = re.search(r"<v>(.*?)</v>", corps, re.S)
                if 't="s"' in attributs and v:
                    t = communs[int(v[1])]
                elif "<is>" in corps:
                    t = clair(corps)
                elif 't="str"' in attributs and v:
                    t = clair(v[1])
                else:
                    t = ""
                    # date Excel entre 1980 et 2080, en première colonne
                    if v and re.search(r'\br="A\d+"', attributs) and re.fullmatch(r"\d{5}(?:\.0+)?", v[1]):
                        dates += 29221 <= float(v[1]) <= 65745
                if t:
                    textes.append(t)
                    dates += bool(re.search(r'\br="A\d+"', attributs) and re.fullmatch(r"\d{4}-\d\d-\d\d|\d\d/\d\d/\d{4}", t))
            sortie[nom] = {"textes": textes, "dates": dates}
        return sortie, fautes, lire("docProps/core.xml")


def controler(J: dict, pdf: Path, classeur: Path | None, page: str, series: bool) -> list[str]:
    """Fautes qui interdisent la publication."""
    try:
        import pypdf
    except ImportError:
        sys.exit("pypdf manque : pip install pypdf")
    fautes = [f"{f.name} : plus de {TAILLE_MAX} Mo" for f in (pdf, classeur) if f and f.stat().st_size > TAILLE_MAX * 1e6]

    lecteur = pypdf.PdfReader(pdf)
    meta = lecteur.metadata or {}
    fautes += [f"PDF : métadonnée {c} absente" for c in ("/Title", "/Author") if not meta.get(c)]
    if J["societe"] not in (meta.get("/Title") or ""):
        fautes.append("PDF : la société n'est pas dans le titre du document")
    texte = " ".join(" ".join(p.extract_text() for p in lecteur.pages).split())
    for motif, r in INTERDITS.items():
        if t := re.findall(r".{0,40}(?:" + r + r").{0,30}", texte):
            fautes.append(f"PDF : {motif}, {len(t)} fois, par exemple « {t[0].strip()} »")

    if not classeur:
        for ou, t in (("PDF", texte), ("Page", texte_seul(page))):
            if t := re.findall(r".{0,40}(?:\bclasseurs?\b|\bExcel\b|\bValorisation_\w[\w-]*\.xlsx).{0,30}", t, re.I):
                fautes.append(f"{ou} : renvoi à un classeur qui n'est pas publié, {len(t)} fois, par exemple « {t[0].strip()} »")
    parfeuille, structure, proprietes = feuilles(classeur) if classeur else ({}, [], "")
    fautes += structure
    if classeur and not re.search(r"<dc:title[^>]*>[^<]+<", proprietes):
        fautes.append("Excel : titre absent des propriétés du classeur")
    for nom, f in parfeuille.items():
        for motif, r in INTERDITS.items():
            if t := [x for x in f["textes"] if re.search(r, x)]:
                fautes.append(f"Excel, « {nom} » : {motif}, {len(t)} cellule(s), par exemple « {t[0][:90].strip()} »")
        if f["dates"] > CLOTURES_MAX and not series:
            fautes.append(f"Excel, « {nom} » : série quotidienne de {f['dates']} dates ; les conditions de Yahoo interdisent "
                          "de redistribuer ses cours (--series-autorisees si Mattéo l'a décidé)")

    texte_page = texte_seul(page)
    for motif, r in INTERDITS.items():
        if t := re.search(r, texte_page):
            fautes.append(f"Page : {motif}, « {t[0]} »")
    if absents := sorted(nombres(texte_page) - nombres(texte)):
        fautes.append(f"Page : {len(absents)} nombres absents du PDF ({', '.join(absents[:12])}) ; _build/rapport.html et le PDF ne "
                      "viennent pas de la même version")
    mots = lambda t: Counter(re.findall(r"[a-zà-ÿœ]{4,}", t.lower()))  # noqa: E731
    a, b = mots(texte), mots(texte_page)
    if (ecart := ((a - b) + (b - a)).total()) > .05 * a.total():  # le PDF répète un en-tête et coupe quelques mots
        fautes.append(f"Page : texte différent de celui du PDF ({ecart} mots d'écart sur {a.total()})")
    return fautes


# --- Page ----------------------------------------------------------------------------------------------------------
def lire_rapport(dossier: Path) -> tuple[str, list[Path]]:
    """Corps de l'étude (_build/rapport.html), aux graphiques placés dans graphiques/, et fichiers de ces graphiques."""
    f = dossier / "_build" / "rapport.html"
    if not f.exists():
        sys.exit(f"Fichier absent : {f} ; lancer rapport.py du gabarit sur ce dossier")
    page = re.search(r"<body>(.*)</body>", f.read_text(encoding="utf-8"), re.S)[1].strip()
    images = []

    def placer(m):
        image = dossier / "_build" / "graphiques" / Path(m[1]).name  # le dossier a pu être déplacé depuis
        if not image.exists():
            sys.exit(f"Graphique absent : {image}")
        images.append(image)
        return f'<img{m[0][4:m.start(1) - m.start(0)]}graphiques/{image.name}"'
    page = re.sub(r'<img\b[^>]*?src="([^"]+)"', placer, page)
    # texte de remplacement d'un graphique : le titre de son bandeau
    page = re.sub(r'(<td class="g">([^<]*)</td><td class="centre">[^<]*</td><td class="d">[^<]*</td></tr></table><img\b[^>]*?alt=)""',
                  r'\1"\2"', page)
    page = re.sub(r'(<div class="cas-graph"><img) ([^>]*?alt=)""', r'\1 class="graph" \2"Cours et valeur par action"', page)
    page = page.replace("« ", "«\u00a0").replace(" »", "\u00a0»")
    return page, images


def style(site: Path) -> str:
    """Feuille web de la Revue, lue dans le dernier numéro publié en entier, puis compléments propres aux valorisations."""
    for f in sorted(site.glob("revues/*/index.html"), reverse=True):
        for css in re.findall(r"<style>(.*?)</style>", f.read_text(encoding="utf-8"), re.S):
            if ".revue .cv-bandeau" in css:
                complement = (SITE / "outils" / "valorisation_web.css").read_text(encoding="utf-8")
                return f"<style>{css.rstrip()}\n\n{complement}</style>"
    sys.exit("Aucune revue complète dans revues/ : feuille de style introuvable")


def main() -> None:
    a = argparse.ArgumentParser(description="Publie une valorisation dans la section Articles.")
    a.add_argument("dossier", type=Path)
    a.add_argument("--controle", action="store_true", help="contrôler sans rien écrire")
    a.add_argument("--publie", help="date et heure de publication, heure de Paris (défaut : maintenant)")
    a.add_argument("--avec-classeur", action="store_true", help="publier aussi le classeur Excel")
    a.add_argument("--series-autorisees", action="store_true", help="accepter les séries quotidiennes de cours dans le classeur")
    a.add_argument("--apercu", type=Path, help="copie du site où écrire malgré les fautes, pour voir la page ; jamais ce dépôt")
    o = a.parse_args()
    site = o.apercu.resolve() if o.apercu else SITE
    if o.apercu and (site == SITE or (site / ".git").exists()):
        sys.exit("--apercu : donner une copie du site, sans dossier .git")

    J = json.loads((o.dossier / "rapport.json").read_text(encoding="utf-8"))
    nom = f"Valorisation_{re.sub(r'\W+', '_', J['societe']).strip('_')}_{J['date']}"
    pdf, classeur = o.dossier / f"{nom}.pdf", o.dossier / f"{nom}.xlsx" if o.avec_classeur else None
    publies = [f for f in (pdf, classeur) if f]
    if manquants := [f.name for f in publies if not f.exists()]:
        sys.exit("Fichier absent : " + ", ".join(manquants))

    contenu, images = lire_rapport(o.dossier)
    fautes = controler(J, pdf, classeur, contenu, o.series_autorisees)
    for f in fautes:
        print("FAUTE ", f)
    print(f"Contrôle : {len(fautes)} faute(s)")
    if o.controle or (fautes and not o.apercu):
        sys.exit(1 if fautes else 0)

    quand = datetime.strptime(o.publie, "%Y-%m-%d %H:%M") if o.publie else datetime.now(ZoneInfo("Europe/Paris"))
    titre = f"{J['societe']} : valorisation intrinsèque"
    chemin = f"valorisation-{slug(J['societe'])}-{J['date']}/"
    cible = site / "articles" / chemin
    cible.mkdir(parents=True, exist_ok=True)
    adresses = {}
    if not classeur:
        (cible / f"{nom}.xlsx").unlink(missing_ok=True)
    shutil.rmtree(cible / "graphiques", ignore_errors=True)
    (cible / "graphiques").mkdir()
    for f in images:
        shutil.copyfile(f, cible / "graphiques" / f.name)
    for f in publies:
        shutil.copyfile(f, cible / f.name)
        adresses[f] = f"{f.name}?v={hashlib.sha256(f.read_bytes()).hexdigest()[:8]}"  # une version corrigée n'est pas lue en cache

    # Couverture : lien du PDF sous la date, comme la Revue, et date de publication sous l'auteur
    def poser(motif, neuf):
        nonlocal contenu
        contenu, n = re.subn(motif, neuf, contenu, count=1, flags=re.S)
        if n != 1:
            sys.exit(f"Gabarit changé : « {motif} » introuvable dans _build/rapport.html")
    liens = f'<a class="cv-pdf" href="{adresses[pdf]}">Télécharger le PDF</a>'
    if classeur:
        liens += f'<a class="cv-pdf" href="{adresses[classeur]}">Télécharger le classeur</a>'
    publie = (f'<div class="publie">Publié le <time datetime="{quand:%Y-%m-%d}">{quand.day} {MOIS[quand.month - 1]} {quand.year}</time>'
              f" à {quand.hour}h{quand:%M}</div>")
    poser(r'<div class="cv-date">.*?</div>', lambda m: m[0] + liens)
    poser(r'<div class="cv-auteurs">(?:<div class="auteur">.*?</div>)+', lambda m: m[0] + publie)
    poser(r'<p class="corps">', lambda m: '<p class="chapo">')  # premier paragraphe de la lecture : description de la page

    # En-tête (bannière, navigation, mode nuit) et pied de page repris de articles/index.html, un niveau plus bas
    index = site / "articles" / "index.html"
    liste = index.read_text(encoding="utf-8")
    debut, fin = liste.index("<h1>"), liste.index('<hr class="divider">')
    un_niveau = lambda s: s.replace('href="../', 'href="../../').replace('src="../', 'src="../../')  # noqa: E731
    tete = re.sub(r"<title>.*?</title>", f"<title>{html.escape(titre)} · Nemeton Intl.</title>", un_niveau(liste[:debut]), count=1)
    (cible / "index.html").write_text(f'{tete}{style(site)}\n<article class="revue">{contenu}\n</article>\n{un_niveau(liste[fin:])}',
                                      encoding="utf-8", newline="")

    ligne = (f'<li><a href="{chemin}">{html.escape(titre)}</a> <span>du {quand:%d/%m/%Y}</span> · <a href="{chemin}{adresses[pdf]}">PDF</a>'
             + (f' · <a href="{chemin}{adresses[classeur]}">Excel</a>' if classeur else "") + "</li>\n")
    milieu = re.sub(rf'<li><a href="{re.escape(chemin)}">.*?</li>\n', "", liste[debut:fin]).replace(VIDE + "\n", "")
    milieu = re.sub(r"<h2>\d{4}</h2><ul>\n</ul>\n", "", milieu)
    annee = f"<h2>{quand:%Y}</h2><ul>\n"
    milieu = milieu.replace(annee, annee + ligne, 1) if annee in milieu else \
        milieu.replace("</h1>\n", f"</h1>\n{annee}{ligne}</ul>\n", 1)
    index.write_text(liste[:debut] + milieu + liste[fin:], encoding="utf-8", newline="")
    subprocess.run([sys.executable, str(SITE / "outils" / "referencement.py"), str(site)], check=True)
    print(f"Écrit : articles/{chemin}")


if __name__ == "__main__":
    main()
