# Nemeton Intl.

Site de publication de Nemeton Intl., hébergé sur GitHub Pages : **https://nemeton-intl.fr**

Le site regroupe trois sections, accessibles depuis la barre de navigation présente sous la bannière de chaque page :

| Section | Dossier | Contenu |
|---|---|---|
| Brief quotidien | [`briefs/`](briefs/) | Briefs publiés chaque jour |
| Revue hebdomadaire | [`revues/`](revues/) | Revues de la semaine, lisibles en entier sur le site, et leur PDF |
| Articles | [`articles/`](articles/) | Articles de fond |

## Structure du dépôt

```
.
├── index.html              # Page d'accueil
├── logo.png                # Logo affiché en haut à gauche de chaque page
├── CNAME                   # Nom de domaine personnalisé (nemeton-intl.fr)
├── .nojekyll               # Désactive Jekyll : les fichiers sont servis tels quels
├── briefs/
│   └── index.html
├── revues/
│   ├── index.html          # Liste des revues
│   └── AAAA-SS/            # Un dossier par revue (année-semaine)
│       ├── index.html      # La revue complète (depuis le N°50 ; résumé pour les N°47 à 49)
│       ├── graphiques/     # Graphiques SVG de la revue
│       └── Revue_Hebdomadaire_NSS_AAAA-MM-JJ.pdf
├── articles/
│   └── index.html
└── confidentialite/
    └── index.html      # Politique de confidentialité (lien dans le pied de page)
```

Le site est composé uniquement de pages HTML statiques, sans générateur ni dépendance.

## Publier une nouvelle revue hebdomadaire

Le workflow `publication` du dépôt financial_brief le fait (`moteur/publier.py`) : dans `revues/AAAA-SS/`, le PDF et
la page du numéro (`index.html` et `graphiques/`), la revue complète lisible sur le site (depuis le N°50, 18/12/2026),
générée avec le PDF à partir du même gabarit ; et une ligne **en haut** de la liste de l'année dans
[`revues/index.html`](revues/index.html) :
```html
<li><a href="2026-50/">Revue Hebdomadaire N°50</a> <span>du 12/12/2026</span> · <a href="2026-50/Revue_Hebdomadaire_N50_2026-12-12.pdf">PDF</a></li>
```
L'en-tête (bannière, navigation, mode nuit) et le pied de page de la page du numéro sont repris de `revues/index.html`
à chaque publication : une modification de la barre de navigation s'applique aux revues publiées ensuite (les pages
déjà en ligne gardent la leur). La mise en page de la revue vient de `gabarit/web.css` du dépôt financial_brief ; la
page est plus large que les autres (60rem) et suit le mode nuit.
Les briefs quotidiens sont publiés de même par le workflow `publication` du dépôt daily_brief.

## Référencement

Après chaque publication, les deux workflows lancent `python outils/referencement.py <site>` (sans dépendance), qui :
- écrit dans `<head>` de chaque page un bloc entre `<!-- referencement … -->` et `<!-- /referencement -->` (description,
  adresse canonique, balises Open Graph pour les aperçus de liens, données structurées `NewsArticle` pour un brief ou une
  revue). Ne pas modifier ce bloc à la main : il est réécrit. La description d'une page se change dans `DESCRIPTIONS` du
  script ; à défaut, c'est le chapeau de la page (`<p class="chapo">`) ;
- ajoute au pied de page les liens « Mentions légales » et « Plan du site » s'ils manquent (liste `PIED`) ;
- réécrit `plan-du-site/index.html`, `sitemap.xml` et `llms.txt`.

Après une modification à la main (nouvelle page, page retirée), relancer le script à la racine : `python outils/referencement.py .`

Les sections *Brief quotidien* et *Articles* suivent le même principe : un fichier par publication dans le dossier de la section, et un lien dans son `index.html`.

## Barre de navigation

Chaque page contient le même bloc `<nav class="sections">` et le CSS associé (variables `:root` comprises) dans sa balise `<style>`. La barre n'a pas de fond : les onglets sont de simples liens en majuscules espacées. Sur la page de la section courante, le lien porte l'attribut `aria-current="page"`, qui le souligne.

Lors de la création d'une nouvelle page (ou si une page est générée par un script), il faut reprendre ce bloc et ce CSS, sinon la barre n'apparaîtra pas.

Charte graphique : les couleurs, l'arrondi et les polices sont déclarés une seule fois par page, sous forme de variables CSS dans le bloc `:root` en tête de `<style>`. Toutes les nuances de bleu partagent la teinte de la bannière (`#003366`, 210°). Pour modifier la charte, il faut changer ces variables dans les 4 pages.

| Variable | Valeur | Usage |
|---|---|---|
| `--bleu` | `#003366` | Titres, liens et onglets, soulignement de l'onglet actif, bouton |
| `--bleu-survol` | `#0083C1` | Survol de tous les boutons et liens d'accès (onglets, bouton newsletter, bouton du menu, analyses) |
| `--bleu-clair` | `#E3EDF7` | Fond des listes et de l'encadré newsletter |
| `--gris` | `#52616F` | Dates, mentions secondaires |
| `--texte` | `#192129` | Texte courant |
| `--rayon` | `8px` | Arrondi des angles (bannière, listes, encadré, bouton) |
| `--police-titre` | Spectral | Titres (`h1`, `h2`) et noms des analyses |
| `--police-texte` | Source Sans 3 | Texte courant, barre de navigation, bouton |

Les deux polices sont chargées depuis Google Fonts (balises `<link>` en tête de chaque page).

## Prévisualiser en local

Passer par un serveur local plutôt que d'ouvrir les fichiers directement : avec `file://`, les liens vers les dossiers (`revues/`, etc.) n'ouvrent pas leur `index.html`.

- **VS Code** : installer l'extension *Live Server*, puis clic droit sur `index.html` → *Open with Live Server*. La page se recharge à chaque enregistrement.
- **Python** : à la racine du dépôt, lancer `python -m http.server 8000`, puis ouvrir http://localhost:8000.

## Mise en ligne

GitHub Pages publie automatiquement le contenu de la branche `main`. Après un push, le site est mis à jour en une à deux minutes ; le suivi du déploiement se fait dans l'onglet **Actions** du dépôt.

Les navigateurs peuvent garder une page en cache jusqu'à 10 minutes : en cas de doute, recharger avec **Ctrl+F5**.

Ne pas supprimer le fichier `CNAME`, sinon le site n'est plus servi sur nemeton-intl.fr.
