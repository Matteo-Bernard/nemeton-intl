#!/usr/bin/env python3
"""Publication d'une valorisation de société dans la section Articles (Mattéo, 24/12/2026).

Usage, à la racine du site :
    pip install pypdf
    python outils/publier_valorisation.py <dossier de la valorisation> --controle     # contrôle seul, rien n'est écrit
    python outils/publier_valorisation.py <dossier de la valorisation> [--publie "AAAA-MM-JJ HH:MM"]

Le dossier contient rapport.json et Valorisation_<Société>_<date>.pdf. Le PDF est publié seul (Mattéo, 24/12/2026) ; il ne
renvoie donc à aucun classeur. --avec-classeur publie aussi le .xlsx du même nom. Le script :
1. contrôle les fichiers : le dépôt est public, un fichier poussé, même sur une branche, est déjà diffusé. Une FAUTE
   interdit la publication ; elle se corrige dans la valorisation, pas ici ;
2. écrit articles/valorisation-<société>-<date>/ : la page (résumé tiré de rapport.json) et le PDF ;
3. ajoute, ou remplace, la ligne de l'étude dans articles/index.html, puis relance outils/referencement.py.
Aucun chiffre n'est calculé : la page reprend ceux du rapport, et vérifie que chacun figure dans le PDF.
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
STYLE = """<style>.chapo { font-size: 1.1rem; } .signature { color: var(--gris); font-size: .85rem; text-align: left; } ul.resume { list-style: disc; padding-left: 1.2rem; } ul.resume li { border: 0; padding: .25rem 0; line-height: 1.5; } .fichiers { display: flex; flex-wrap: wrap; justify-content: center; gap: .8rem; margin: 1.6rem 0; } .fichiers a.btn { text-align: center; } .fichiers small { display: block; font-weight: 400; } h3 { font-family: var(--police-titre); font-weight: 600; color: var(--bleu); font-size: 1.15rem; margin: 1.3rem 0 .3rem; } h3 + p { margin-top: 0; } .effet { border-left: 3px solid var(--bleu); padding-left: .8rem; } .avis { color: var(--gris); font-size: .85rem; }</style>"""


# --- Texte ---------------------------------------------------------------------------------------------------------
def convention(s: str) -> str:
    """Conventions de la Revue, comme dans le PDF : « 45 746,9 M€ » devient « 45,746.9 M EUR ». Les valeurs ne changent pas."""
    esp, nb = "[ \u00a0\u202f]", "\u00a0"
    s = re.sub(r"(?<=\d),(?=\d)", ".", s)
    s = re.sub(rf"(?<![\d.])\d{{1,3}}(?:{esp}\d{{3}})+(?!\d)", lambda m: re.sub(esp, ",", m[0]), s)
    s = re.sub(rf"(?<=\d){esp}%", "%", s)
    for signe, code in (("€", "EUR"), (r"\$", "USD")):
        s = re.sub(rf"(?<=\d){esp}?Mds?{esp}?{signe}", f"{nb}Mds{nb}{code}", s)
        s = re.sub(rf"(?<=\d){esp}?M{signe}", f"{nb}M{nb}{code}", s)
        s = re.sub(rf"(?<=\d){esp}?{signe}", f"{nb}{code}", s)
    return s


def rendre(s: str) -> str:
    """Texte de rapport.json en HTML : conventions de nombres, gras et italique."""
    s = html.escape(convention(s), quote=False)
    return re.sub(r"\*(.+?)\*", r"<em>\1</em>", re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s))


def nombres(s: str) -> set[str]:
    return {x.rstrip(".,").replace(",", "") for x in re.findall(r"(?<![\w.])\d[\d,.]*", s)}


def slug(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def taille(f: Path) -> str:
    o = f.stat().st_size
    return f"{o / 1e6:.1f} Mo" if o >= 1e6 else f"{o / 1e3:.0f} Ko"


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


def controler(J: dict, pdf: Path, classeur: Path | None, page: str, series: bool) -> tuple[list[str], str, int]:
    """Fautes, texte du PDF et nombre de pages."""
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
        for ou, t in (("PDF", texte), ("Page (rapport.json)", html.unescape(re.sub(r"<[^>]+>", " ", page)))):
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

    texte_page = html.unescape(re.sub(r"<[^>]+>", " ", page))
    for motif, r in INTERDITS.items():
        if t := re.search(r, texte_page):
            fautes.append(f"Page (rapport.json) : {motif}, « {t[0]} »")
    if absents := sorted(nombres(texte_page) - nombres(texte)):
        fautes.append(f"Page : nombres absents du PDF ({', '.join(absents)}) ; rapport.json et le PDF ne concordent plus")
    return fautes, texte, len(lecteur.pages)


# --- Page ----------------------------------------------------------------------------------------------------------
def corps(J: dict) -> str:
    """Résumé de l'étude, tiré de rapport.json."""
    premier, *suite = J["fiche"]["paragraphes"]
    h = [f'<p class="chapo">{re.sub("</?strong>", "", rendre(premier))}</p>', "@SIGNATURE@", "@FICHIERS@"]
    for liste in J["couverture"]["listes"]:
        h += [f'<h2>{rendre(liste["titre"])}</h2>', '<ul class="resume">'] + [f"<li>{rendre(p)}</li>" for p in liste["points"]] + ["</ul>"]
    if suite:
        h += ["<h2>Lecture de la valorisation</h2>"] + [f"<p>{rendre(p)}</p>" for p in suite]
    if J["fiche"].get("contexte"):
        h.append("<h2>Éléments de contexte</h2>")
        for c in J["fiche"]["contexte"]:
            h += [f'<h3>{rendre(c["titre"])}</h3>', f'<p>{rendre(c["situation"])}</p>',
                  f'<p class="effet"><strong>Dans la valorisation.</strong> {rendre(c["valorisation"])}</p>']
    return "\n".join(h)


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

    contenu = corps(J)
    fautes, _, pages = controler(J, pdf, classeur, contenu, o.series_autorisees)
    for f in fautes:
        print("FAUTE ", f)
    print(f"Contrôle : {len(fautes)} faute(s)")
    if o.controle or (fautes and not o.apercu):
        sys.exit(1 if fautes else 0)

    quand = datetime.strptime(o.publie, "%Y-%m-%d %H:%M") if o.publie else datetime.now(ZoneInfo("Europe/Paris"))
    evaluation = datetime.strptime(J["date"], "%Y-%m-%d").strftime("%d/%m/%Y")
    titre = f"{J['societe']} : valorisation intrinsèque"
    chemin = f"valorisation-{slug(J['societe'])}-{J['date']}/"
    cible = site / "articles" / chemin
    cible.mkdir(parents=True, exist_ok=True)
    adresses = {}
    if not classeur:
        (cible / f"{nom}.xlsx").unlink(missing_ok=True)
    for f in publies:
        shutil.copyfile(f, cible / f.name)
        adresses[f] = f"{f.name}?v={hashlib.sha256(f.read_bytes()).hexdigest()[:8]}"  # une version corrigée n'est pas lue en cache

    signature = (f'<p class="signature">{html.escape(pdf_auteur(pdf))} · Nemeton Intl. · Évaluation au {evaluation} · Publié le '
                 f'<time datetime="{quand:%Y-%m-%d}">{quand:%d/%m/%Y}</time> à {quand.hour}h{quand:%M}</p>')
    fichiers = (f'<p class="fichiers"><a class="btn" href="{adresses[pdf]}">Lire le rapport<small>PDF, {pages} pages, {taille(pdf)}</small></a>'
                + (f'<a class="btn" href="{adresses[classeur]}">Télécharger le classeur<small>Excel, {taille(classeur)}</small></a>'
                   if classeur else "") + "</p>")
    avis = ('<p class="avis">Une valorisation est une estimation conditionnelle à ses hypothèses, à la date d\'évaluation. Elle ne '
            "constitue ni une recommandation d'investissement, ni un objectif de cours. La méthode, les sources et les "
            "avertissements complets figurent dans le rapport.</p>")
    contenu = contenu.replace("@SIGNATURE@", signature).replace("@FICHIERS@", fichiers)

    # En-tête (bannière, navigation, mode nuit) et pied de page repris de articles/index.html, un niveau plus bas
    index = site / "articles" / "index.html"
    liste = index.read_text(encoding="utf-8")
    debut, fin = liste.index("<h1>"), liste.index('<hr class="divider">')
    un_niveau = lambda s: s.replace('href="../', 'href="../../').replace('src="../', 'src="../../')  # noqa: E731
    tete = re.sub(r"<title>.*?</title>", f"<title>{html.escape(titre)} · Nemeton Intl.</title>", un_niveau(liste[:debut]), count=1)
    (cible / "index.html").write_text(f"{tete}{STYLE}\n<h1>{html.escape(titre)}</h1>\n{contenu}\n{avis}\n{un_niveau(liste[fin:])}",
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


def pdf_auteur(pdf: Path) -> str:
    import pypdf
    return (pypdf.PdfReader(pdf).metadata or {}).get("/Author") or "Nemeton Intl."


if __name__ == "__main__":
    main()
