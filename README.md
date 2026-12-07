# Nemeton Intl.

Site de publication de Nemeton Intl., hébergé sur GitHub Pages : **https://nemeton-intl.fr**

Le site regroupe trois sections, accessibles depuis la barre de navigation présente sous la bannière de chaque page :

| Section | Dossier | Contenu |
|---|---|---|
| Brief quotidien | [`briefs/`](briefs/) | Briefs publiés chaque jour |
| Revue hebdomadaire | [`revues/`](revues/) | Revues de la semaine, au format PDF |
| Articles | [`articles/`](articles/) | Articles de fond |

## Structure du dépôt

```
.
├── index.html              # Page d'accueil
├── banniere.png            # Bannière affichée en haut de chaque page
├── CNAME                   # Nom de domaine personnalisé (nemeton-intl.fr)
├── .nojekyll               # Désactive Jekyll : les fichiers sont servis tels quels
├── briefs/
│   └── index.html
├── revues/
│   ├── index.html          # Liste des revues
│   └── AAAA-SS/            # Un dossier par revue (année-semaine)
│       └── Revue_Hebdomadaire_NSS_AAAA-MM-JJ.pdf
└── articles/
    └── index.html
```

Le site est composé uniquement de pages HTML statiques, sans générateur ni dépendance.

## Publier une nouvelle revue hebdomadaire

1. Créer un dossier `revues/AAAA-SS/` (par exemple `revues/2026-50/`).
2. Y déposer le PDF, nommé `Revue_Hebdomadaire_NSS_AAAA-MM-JJ.pdf`.
3. Dans [`revues/index.html`](revues/index.html), ajouter une ligne **en haut** de la liste de l'année :
   ```html
   <li><a href="2026-50/Revue_Hebdomadaire_N50_2026-12-12.pdf">Revue Hebdomadaire N°50</a> <span>du 12/12/2026</span></li>
   ```
   Pour une nouvelle année, ajouter un titre `<h2>AAAA</h2>` suivi d'une nouvelle liste `<ul>`.
4. Commiter et pousser sur `main`.

Les sections *Brief quotidien* et *Articles* suivent le même principe : un fichier par publication dans le dossier de la section, et un lien dans son `index.html`.

## Barre de navigation

Chaque page contient le même bloc `<nav class="sections">` et le CSS associé dans sa balise `<style>`. Sur la page de la section courante, le lien porte l'attribut `aria-current="page"`, qui le met en surbrillance.

Lors de la création d'une nouvelle page (ou si une page est générée par un script), il faut reprendre ce bloc et ce CSS, sinon la barre n'apparaîtra pas.

Charte graphique :

| Usage | Couleur |
|---|---|
| Titres, texte des liens, onglet actif | `#003366` |
| Fond de la barre et des listes | `#DCECF5` |
| Survol des onglets | `#C3DDEC` |
| Texte courant | `#1D1D1B` |

## Prévisualiser en local

Passer par un serveur local plutôt que d'ouvrir les fichiers directement : avec `file://`, les liens vers les dossiers (`revues/`, etc.) n'ouvrent pas leur `index.html`.

- **VS Code** : installer l'extension *Live Server*, puis clic droit sur `index.html` → *Open with Live Server*. La page se recharge à chaque enregistrement.
- **Python** : à la racine du dépôt, lancer `python -m http.server 8000`, puis ouvrir http://localhost:8000.

## Mise en ligne

GitHub Pages publie automatiquement le contenu de la branche `main`. Après un push, le site est mis à jour en une à deux minutes ; le suivi du déploiement se fait dans l'onglet **Actions** du dépôt.

Les navigateurs peuvent garder une page en cache jusqu'à 10 minutes : en cas de doute, recharger avec **Ctrl+F5**.

Ne pas supprimer le fichier `CNAME`, sinon le site n'est plus servi sur nemeton-intl.fr.
