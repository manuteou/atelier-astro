# Atelier astro

Un pipeline de traitement Siril dans une interface web locale, pour **toute caméra couleur**
(Seestar, autres télescopes intelligents, lunette ou télescope + caméra astro couleur, avec ou sans darks/flats) :
la technique est automatisée, chaque choix de rendu se fait sur des **variantes côte à côte** avec curseurs,
et tes réglages préférés s'enregistrent en **presets**. De l'inventaire des sessions jusqu'à la fiche PDF.

## Installation

Il te faut :
1. **Python 3.10 ou plus récent** (python.org ; sous Windows, cocher « Add to PATH »).
2. **Siril 1.4** (siril.org). L'appli pilote `siril-cli`, l'outil en ligne de commande installé avec Siril.
3. **En option**, les outils de traitement que tu utilises déjà, installés comme scripts dans Siril : GraXpert
   (`GraXpert-AI.py`), les outils RC Astro (`BlurXTerminator.py`, `NoiseXTerminator.py`, `StarXTerminator.py`,
   licence payante), `Statistical_Stretch.py`, StarNet… Aucun n'est obligatoire : pour chaque fonction, tu choisis
   l'outil dans Réglages, ou les outils intégrés à Siril (voir « Outils de traitement au choix »).

Puis :
1. Récupère l'appli : `git clone <adresse du dépôt>`, ou « Code › Download ZIP » sur la page du dépôt.
2. Lance-la : double-clic sur **`lancer.bat`** (Windows), ou `./lancer.sh` (macOS, Linux). Le premier lancement
   installe les bibliothèques Python (quelques minutes), puis le navigateur s'ouvre sur `http://127.0.0.1:8765`.
3. **Réglages** (en haut à droite) : dossier des sessions (`D:\Astrophoto` par défaut) et chemin de
   `siril-cli` (cherché tout seul dans les dossiers d'installation habituels de Siril).

Tes réglages sont enregistrés dans `config.json` et tes presets dans `presets/`, à côté de l'appli : ils ne
sont jamais envoyés sur le dépôt.

Rien ne sort de ton PC : le serveur n'écoute que sur ta machine (127.0.0.1). Seule la carte du ciel de la
fiche télécharge une fois les données d3-celestial.

## Importer tes poses : « Nouveau projet » → « Importer un dossier »

Tu indiques n'importe quel dossier (copie son chemin depuis l'Explorateur) : le dossier du Seestar, une clé,
un dossier en vrac avec des sous-dossiers, plusieurs appareils, filtres et nuits mélangés. L'appli lit l'en-tête
de **chaque** pose (appareil par INSTRUME ou focale, filtre, date, cible, taille) et propose des sessions :
une cible + un appareil + un filtre + une nuit (une pose prise après minuit compte pour la nuit de la veille).
Les fichiers empilés, darks et flats sont écartés et comptés. Tu coches les sessions, puis « Ranger et créer
le projet » crée `D:\Astrophoto\<CIBLE>_<APPAREIL>_<FILTRE>_<NUIT>\lights\` :

- **Liens** (par défaut) : aucune place disque en plus, fichiers d'origine intacts. Possible seulement sur le
  même disque que `D:\Astrophoto` ; sinon l'appli copie automatiquement.
- **Copier** : originaux intacts, mais la place est doublée.
- **Déplacer** : vide le dossier d'origine.

Réimporter le même dossier ne duplique rien ; ajouter une nouvelle nuit à une cible existante l'ajoute au projet
(les étapes déjà validées passent « à refaire »). Un dossier de session rangé à la main qui mélange deux
appareils ou deux filtres est refusé à la création du projet, avec la raison.

## Organisation des fichiers

Comme le pipeline : sessions dans `D:\Astrophoto\<SESSION>\lights\*.fit`, projet créé dans
`D:\Astrophoto\<CIBLE>_combined\` avec `process\` (séquences), `essais\` (une sortie par variante, jamais
écrasée), `apercus\`, `exports\`, `fiche\`, `NOTES.md` (réécrit à chaque validation) et `project.json` (l'état).
Les scripts Siril générés sont gardés dans `_scripts\` : on peut toujours voir exactement ce qui a été lancé.

## Déroulé

| Phase | Étapes |
|---|---|
| Stacking | S1 inventaire, choix des filtres (A / B / C) et des appareils · S2 conversion, `register -2pass`, tri du fond de ciel · S3 `seqapplyreg` + `stack` (mode B : deux stacks contrôlés par STACKCNT) · S3B combinaison des appareils (seulement avec plusieurs appareils ; en mode B, filtre par filtre) · S4 mesure FWHM / S/N, projection et qualité du ciel en mag/arcsec² (facultatif) |
| 1 · Linéaire | P0 recadrage (rectangle dessiné sur le stack) · P1 GraXpert (trois lissages, image du fond retiré sous chaque variante) · P2 SPCC + correction S50 Pro · P3 BXT · P4 NXT linéaire |
| 2 · Étirement et étoiles | P5 étirement (autostretch, mtf calé sur le fond, autoghs, Statistical Stretch) + neutralisation par canal · P6 StarX · P6H halos et reflets des étoiles brillantes sur le calque sans étoiles (cœur résiduel remplacé, lueur retirée, reflets entourés d'un cercle effacés ; facultatif) · P6N noirs du fond sur le calque sans étoiles, avec aplanissement du fond en option (facultatif) · P6B piste secondaire (mode B) · P7 étoiles (sélection étoile par étoile avec diversité et étagement des tailles — pied resserré façon puissance, éclat du cœur gardé —, puissance, garder, supprimer ; amas protégé par un clic) · P7T image naturelle |
| 3 · Couleurs et export | P8 couleurs, **une seule étape réglée en direct** : une base (naturelle · par gaz Hα / OIII avec le filtre LP, rendu fidèle — hydrogène rouge, oxygène bleu-vert — ou fantaisie : deux couleurs au choix, palettes HOO et cuivre-bleu · dégradé de deux couleurs ou teinte prête · base calculée : galaxie « objet entier », doré/lave, bleu froid, régions HII du LP), le réglage fin (température, teinte, rotation, saturations, vibrance, luminosité, ombres et hautes lumières, contraste local, noirs) et la couleur des étoiles, dans un seul panneau de curseurs ; l'aperçu change à chaque mouvement, mémos A/B/C côte à côte, bouton « Proposer des réglages » d'après des mesures, puis application en pleine résolution · P9 fusion en écran · P10 NXT final · P11 retouches locales (éditeur : outil point vert ou anneau d'étoile, zoom à la molette, clic sur le défaut, correction visible tout de suite) · P12 export (JPEG HD/partage, TIFF 16 bits, sRGB, rotation exacte) |
| Fiche | P13 fiche PDF (carte du ciel, histoire, anecdote, images, fiche technique depuis le projet). Pré-remplis d'après les données : lieu (SITELAT/SITELONG des poses -> ville et région via OpenStreetMap), constellation et coordonnées, visibilité calculée pour ton lieu, phrases sur les images. Bouton « Brouillon des textes (Ollama) » : nom usuel, taille, catalogues, découverte, nom, nature, anecdote, à vérifier |

Sur chaque étape : tu règles une ou plusieurs variantes (A, B, C… jusqu'à 6), **Lancer**, puis tu compares
les aperçus (image complète + même zone de zoom pour toutes, mesures chiffrées, alertes de `controle.py`)
et tu **valides** celle que tu gardes. « Affiner » repart des réglages d'une variante pour en créer une autre
(« un peu plus noir »). Les étapes facultatives peuvent être passées.

**Revenir en arrière** : clique sur n'importe quelle étape validée, relance-la, valide une autre variante :
toutes les étapes suivantes passent « à refaire » (orange), rien n'est perdu.

**Visionneuse** (clic sur un aperçu) : « Zone de zoom » (zone de détail commune à toutes les variantes),
« Cadrer » (rectangle de recadrage en P0, zone de contrôle de l'aplanissement en P8, zones mesurées en S4),
« Point » (centre d'un amas en P7, défaut à retoucher en P11). Les coordonnées sont celles de l'image
affichée, pleine résolution, y depuis le haut ; l'appli fait la conversion en lignes FITS là où il faut.

**Presets** : enregistre les réglages validés d'un projet sous un nom (« nébuleuse sans étoiles, fond noir »).
Appliqué à un autre projet, un preset **pré-remplit** les réglages des étapes de rendu ; il ne lance rien et
chaque étape garde aperçu et validation. Le cadrage, les retouches et la fiche n'y sont jamais enregistrés.
Fichiers JSON dans `presets\`.

## Choisir les poses à écarter (S3)

Le tri de S2 classe les poses en trois niveaux : **rejets nets** (fond au moins deux fois plus clair, ou presque plus
d'étoiles : cochés d'office), **mitigées** (fond nettement inhabituel, voile léger : à toi de décider) et **proches de
la limite** (fond +10 %, étoiles moins nombreuses ou moins fines : gardées, mais montrées). Une liste compacte par
niveau : une case par pose (cochée = écartée), une case par bloc pour tout cocher ou décocher, et « voir » pour ouvrir
l'image d'une pose ou la pose typique de la nuit. Les cases remplissent « Poses à écarter ».

## Suivre, annuler, comparer

- La barre du bas montre le traitement en cours : étape, variante, progression de Siril. **Annuler** arrête
  Siril (et ses scripts) aussitôt ; l'étape n'enregistre rien, les étapes validées restent intactes.
- **Comparer** (sur chaque étape) : rideau avant/après entre la référence et les variantes, zoom identique des
  deux côtés, en option en pleine résolution.
- Dans les résultats, la molette sur une image zoome **toutes** les variantes au même endroit (glisser pour se
  déplacer, double-clic pour revenir).

## Matériel, filtres, calibration : rien n'est propre à une marque

- **Matériel** : l'appli lit l'instrument (`INSTRUME` / `TELESCOP`), la focale (`FOCALLEN`) et la taille des pixels
  (`XPIXSZ`) dans les poses. Un appareil = un instrument à une focale. Sa fiche (bouton **Matériel**) est créée
  d'elle-même et se corrige : nom affiché, ouverture, pixels, capteur et filtre pour SPCC (noms de la base de
  Siril ; capteur vide = calibration photométrique PCC), correction de couleur éventuelle (Seestar S50 Pro).
  Les fiches valent pour tous les projets.
- **Filtres** : classés **bi-bande** (codé « LP » : LP du Seestar, L-eXtreme, L-eNhance, ALP-T, Duo, tribande…)
  ou **large bande** (codé « IRCUT » : UV/IR cut, IRCUT, L-Pro, CLS, sans filtre). Le vrai nom reste affiché.
  Un nom inconnu est classé large bande (affiché en avertissement à l'import).
- **Calibration** : l'import range les darks (même durée de pose, ±0,5 s), flats (même filtre, nuit la plus
  proche), offsets et darks de flats avec les poses correspondantes (même appareil, même taille d'image), dans
  `darks\`, `flats\`, `offsets\`, `darkflats\` de chaque session. S2 fabrique alors les maîtres (`_maitres\`)
  et calibre les poses (`_calibrees\`, `calibrate … -cfa -equalize_cfa`, `-cc=dark` avec des darks) avant
  l'alignement. Sans fichiers de calibration (cas du Seestar), les poses sont utilisées telles quelles.
  Attention à la place disque : les poses calibrées sont des copies en 32 bits.
- **Caméras mono** (roue à filtres LRGB / SHO) : **pas gérées** ; les poses sans matrice de Bayer sont écartées
  à l'import avec la raison.

## Outils de traitement au choix (Réglages > Outils)

| Fonction | Choix |
|---|---|
| Extraction du fond (P1, S3B, piste B) | GraXpert (IA) · Siril intégré (`subsky -rbf`) · commande perso · aucun |
| Netteté (P3) | BlurXTerminator · Siril intégré (`makepsf stars` + `rl`, itérations réglables) · commande perso · aucun |
| Débruitage (P4, P10) | NoiseXTerminator · GraXpert (`-denoise -strength`) · Siril intégré (`denoise -mod=`) · commande perso · aucun |
| Séparation des étoiles (P6) | StarXTerminator · StarNet (via Siril, StarNet installé et déclaré dans Siril) · commande perso · aucun |

« Commande perso » : une ou plusieurs commandes Siril (par exemple le `pyscript` d'un autre outil), `{force}`
est remplacé par le réglage de force de l'étape. « Aucun » rend l'étape sans objet (pour les étoiles : elles
restent dans l'image, les couleurs se font sur l'image entière). Avec un autre outil que StarXTerminator, le
calque d'étoiles est déduit exactement (inverse de la fusion en écran).

## Plusieurs appareils sur la même cible (ex. S50 Pro + S30 Pro, ou deux lunettes)

L'appareil de chaque session est lu dans l'en-tête des poses (INSTRUME, sinon la focale : ~260 mm = S50,
~160 mm = S30). Avec plusieurs appareils dans un projet :

1. **S1** : tu choisis l'appareil principal (sa géométrie sert de référence, en général le S50) et les modèles
   (S50 Pro ou S50, S30 Pro ou S30 : la correction de capteur OS08B10 ne s'applique qu'au S50 Pro).
2. **S2 / S3** : une séquence et un stack par appareil (`process_S50`, `process_S30`, `<CIBLE>_S50_stack.fit`…),
   chacun avec son propre tri du fond. « Poses à écarter » s'écrit par appareil : `S50: 4,7 ; S30: 2`.
3. **S3B, combinaison** : chaque stack est recadré de ses bords peu couverts puis passe dans GraXpert (une fois
   par appareil, réutilisé d'une variante à l'autre) ; le S30 est aligné sur le S50 par les étoiles, échelle
   (x1,625 attendu) et rotation comprises, remis à sa géométrie, égalisé sur lui canal par canal (même fond,
   même réponse couleur), puis combiné en linéaire. Poids : inverse du bruit mesuré, divisé par l'agrandissement²
   (un pixel du S30 couvre ~2,6 pixels du S50, donc moins de mesures indépendantes à surface égale). Les zones que
   le S30 ne couvre pas gardent le S50 seul. Variantes proposées : combinaison poids x1, poids x0,5, principal seul.
4. La suite est inchangée. P1 (GraXpert) est sautée, déjà faite par appareil. SPCC se fait une fois, sur le
   résultat, avec le profil du principal. La fiche donne poses et intégration par appareil.

À regarder au premier essai réel : le nombre d'étoiles communes et l'écart résiduel (au-dessus de 1 px, alerte),
l'échelle mesurée comparée aux focales (alerte au-delà de 5 %), et surtout le zoom « combinaison / principal seul »
sur des étoiles et une zone fine : si la combinaison adoucit trop, baisse le poids ou garde le principal seul.

**Plusieurs appareils et mode B** (deux stacks LP / IRCUT) : en S3, chaque appareil empile chacun de ses filtres à
part (un appareil qui n'a qu'un des deux filtres ne fait que celui-là). En S3B, la combinaison se fait **filtre par
filtre** : les stacks LP de tous les appareils ensemble, les stacks IRCUT ensemble, chacun égalisé seulement sur un
stack du même filtre. Tous sont remis sur la grille du stack principal de l'appareil principal (LP pour une
nébuleuse, IRCUT pour une galaxie) : les deux résultats ont exactement la même taille, comme l'exige la piste
secondaire du mode B (P6B). Les variantes « principal seul » et « autre(s) appareil(s) seul(s) » s'appliquent à
chaque filtre ; si l'appareil choisi n'a pas l'un des filtres, l'appli prend celui d'un autre appareil et le dit.

## Ce qui a été vérifié, ce qui reste à vérifier

L'appli a été testée de bout en bout (modes A, B nébuleuse, B galaxie, et deux appareils S50 + S30 en modes A
et C) avec un **faux Siril** qui imite les commandes utilisées, sur des données synthétiques (S30 rendu à
l'échelle 160/260 et tourné de 3° : alignement retrouvé à x1,624 et 3,0°, écart résiduel 0,6 px). Elle **n'a pas encore tourné avec le vrai Siril**. Au
premier projet réel, regarde en particulier :

1. **Scripts Python dans `siril-cli`** (GraXpert, BXT, NXT, StarX) : le pipeline les lançait jusqu'ici
   par l'outil Siril de Claude. Si `siril-cli` refuse `pyscript` sans interface, P1 échouera avec le message
   de Siril : c'est le point le plus incertain.
2. **Convention de `crop`** (y depuis le haut ou le bas) : l'appli compare la sortie de Siril à la zone
   demandée et corrige d'elle-même au premier recadrage non symétrique (message dans P0).
3. **`select` / `unselect`** : numérotation à confirmer (Réglages). En mode B, le contrôle STACKCNT arrête
   tout si la sélection n'a pas été prise en compte ; en mode A, compare « poses retenues » au journal.
4. **StarX** : le calque `stars_*.fit` est cherché dans le dossier du projet ; si StarX n'a rien fait
   (licence), l'étape s'arrête au lieu de continuer avec une image non séparée.
5. **SPCC** : commandes reprises de `couleurs.md`, jamais exécutées dans le pipeline. Regarde les médianes.
6. **Ouverture à d'autres matériels et outils** : testée avec une caméra astro fictive (ASI533MC + lunette
   400 mm, darks/flats/offsets, outils Siril + StarNet) et le faux Siril seulement. Les commandes Siril
   intégrées (`subsky`, `makepsf`/`rl`, `denoise`, `starnet`, `pcc`, `calibrate`) et l'option `-denoise` de
   GraXpert-AI.py sont écrites d'après la documentation, **jamais exécutées dans le vrai Siril** : en cas
   d'erreur, le message de Siril s'affiche, et « commande perso » permet de corriger sans toucher au code.

Les étapes déjà marquées « non validées » dans le plugin le restent ici : mode B, `combiner_filtres.py`,
DBXtract (absent de l'appli), étoile marquante (absente).

## Réglages par choix à cliquer (et Ollama, sans texte libre)

- **Réglages rapides** (étapes de rendu) : des phrases toutes faites (« Fond plus noir », « Moins d'étoiles », « Plus
  chaud »…) changent les réglages d'un pas connu, sans modèle, instantanément.
- **Meilleurs réglages par Ollama pour…** : des objectifs à cliquer (« Les réglages les plus sains d'après les
  mesures », puis les mêmes objectifs que les réglages rapides) ; le modèle lit les mesures de la dernière série de
  variantes et propose les réglages. En S3 : « Quelles poses écarter ? », il choisit parmi les poses signalées par
  le tri, jamais d'autres. Modèle : gemma4 par défaut s'il est installé (réglable : `ollama_intent_model`).
- **Avis local (Ollama)** : seulement aux étapes où les chiffres aident à choisir (S3, S3B, S4, P3, P4, P5, P6H, P6N,
  P7, P8, P10).
- **Pas de texte libre** : la demande au modèle est toujours écrite par l'appli à partir d'une liste fermée ; le
  rapport qu'il reçoit est débarrassé des champs saisis (titre, signature, noms) et nettoyé. Une consigne glissée
  dans un champ ne peut donc pas le détourner. Ses réponses sont contrôlées (réglages connus, affichés, dans leurs
  bornes) ; rien n'est lancé, la page dit ce qui a changé.

## Abandonner un projet, ou repartir de zéro

- **Abandonner…** (barre du haut, projet ouvert) : arrête les traitements de ce projet puis supprime son dossier de
  travail (`<CIBLE>_combined`) après confirmation. Les exports pas encore finalisés sont signalés avant. Les poses
  brutes, les travaux finalisés et l'historique des choix ne sont jamais touchés.
- **Nouveau projet** avec un nom de cible déjà utilisé : l'appli demande de **reprendre** le projet (les nouvelles
  nuits s'ajoutent) ou de **repartir de zéro** (l'ancien dossier de travail est supprimé). Pour garder les deux,
  choisir un autre nom de cible.

## Imprimer sur un support de taille fixe (plaque UV…)

Dans « Mes travaux », bouton **Imprimer…** sur chaque travail :
- **Support** : la plaque UV de 35,5 × 28 cm par défaut, ou un autre format (retenu si on le demande). Le support se
  pose dans les deux sens : l'appli choisit le sens qui garde le plus de pixels (réglable : portrait, paysage).
- **Taille imprimée** : toute la plaque (cadre libre), une taille enregistrée (30 × 20, 28 × 28, 20 × 20 cm) ou une
  taille saisie. L'image est alors centrée sur la plaque ; l'appli donne les marges.
- **Cadre** aux proportions exactes, glissé à la souris, taille à la molette. La résolution réelle (ppp) est
  affichée avec un avis : un stack de Seestar (1080 × 1920) donne environ 100 ppp sur toute la plaque, beau à un
  mètre ; une image plus petite sur la plaque monte en résolution.
- **Fichier** : pleine résolution (découpe pixel pour pixel du TIFF 16 bits, aucun rééchantillonnage, ppp inscrits
  pour la taille exacte) ou agrandi à 300 / 360 ppp (Lanczos : plus doux, aucun détail ajouté). Fond perdu en option.
- Sortie : TIFF 16 bits et JPEG qualité maximale dans le sous-dossier `impression` du travail ; rien d'autre n'est
  modifié, et un nouveau fichier ne remplace jamais le précédent.

## Historique des choix : Ollama suit ton goût

- À chaque validation d'une étape où l'avis sert, l'appli note dans `atelier_choix.jsonl` (dossier des sessions) le
  contexte de l'image (type, appareil, mode, Bortle, heures de pose), les variantes proposées avec leurs mesures,
  celle que tu as gardée, et ce qu'Ollama avait proposé s'il a été consulté. Pas pour une étape refaite avec ses
  réglages ni pour une étape faite automatiquement. Rien ne quitte la machine.
- Avec chaque demande d'avis ou de réglages, le modèle voit tes 3 choix passés à la même étape sur les images les plus
  comparables (autres projets seulement ; une étape revalidée remplace l'ancien choix). Sans entraînement, ses
  propositions suivent ta façon de faire. Réglages : « Historique de tes choix » (activer, nombre d'exemples,
  reprendre les choix des projets existants, exporter).
- Plus tard : « Exporter un jeu d'entraînement » écrit `atelier_entrainement.jsonl` (format conversationnel : rapport
  de l'étape → variante et réglages gardés) pour un fine-tuning (LoRA) d'un petit modèle. Cela n'a de sens qu'à partir
  de quelques centaines de choix, et seulement s'il fait mieux que les exemples sur des projets mis de côté.

## Modèles locaux (Ollama) : ce qu'ils valent

Testés le 1er novembre 2026 sur le PC de l'auteur (RTX 5070 12 Go) :
- **Faits de la fiche** : qwen2.5:7b et bonsai-2:27b se trompent sur la plupart des faits (NGC 6960 pris pour une
  région de formation d'étoiles, NGC 7000 pour une nébuleuse planétaire, M33 « découverte par Halley en 1725 »).
  La fiche propose donc d'abord **« Copier la demande pour Claude »** (recherche web, faits sourcés) puis de coller
  sa réponse ; le brouillon Ollama reste en option.
- **Défauts visibles sur une image** (6 défauts fabriqués) : bonsai-2:27b et d3:4b repèrent les défauts grossiers
  (fond teinté, cœur brûlé, bande de bord, image délavée) sans fausse alerte, mais pas les étoiles doublées ni le
  fond écrasé. Les contrôles chiffrés de l'appli détectent déjà ces six défauts : pas d'intégration pour l'instant.
- **Proposer des réglages fins** d'après l'image : sur 5 défauts corrigeables (fond vert, délavé, couleurs ternes,
  dominantes chaude et froide), aucun des deux n'en corrige plus de deux, et ni l'un ni l'autre ne voit les dominantes.
  Le bouton « Proposer des réglages » de l'étape Couleurs (P8) calcule donc ses propositions par des mesures (`color_ops.suggest`,
  testé par `tests/test_suggest.py`).
- **Réglages appliqués à toutes les demandes** : contexte limité à 8 192 jetons (`ollama_num_ctx`) et réflexion
  coupée. Sans cela, bonsai-2:27b occupait 27 Go au lieu de 8,5 Go et répondait 7 fois plus lentement ; avec la
  réflexion, plus de 8 minutes pour une fiche.

## Couleurs : une seule étape, en direct (P8)

Toutes les couleurs se règlent au même endroit, avec un aperçu qui suit chaque curseur (les anciennes étapes
P7BIS couleur des étoiles, P8B couleurs par gaz, P8 compléments et P8F réglage fin sont réunies). Le panneau a cinq
sections repliables :
- **Base** : naturelle (couleurs mesurées) ; **par gaz** (proposée d'office dès qu'il y a du filtre LP : la couleur
  suit le gaz) ; **dégradé** de deux couleurs, fantaisie qui suit la luminosité (teintes prêtes rose, rouge Hα,
  émeraude) ; ou une **base calculée** par script (galaxie « objet entier », doré/lave, bleu froid, régions HII du LP
  en mode B galaxie), préparée une fois en quelques secondes, puis tous les curseurs agissent par-dessus.
- **Couleurs par gaz** : rendu fidèle (hydrogène rouge, oxygène bleu-vert) ou fantaisie (deux couleurs, HOO,
  cuivre-bleu) ; gain de l'OIII (1,2 à peine révélé · 1,8 visible · 2,6 bien visible), luminosité de chaque gaz,
  retrait de l'Hα mêlé à l'OIII, contraste local de l'Hα, force.
- **Dégradé**, **Réglage fin** et **Étoiles** (renfort de couleur K, retrait de l'excès de vert).

Ce qui reste lent n'est fait qu'une fois et gardé en cache : la séparation Hα / OIII avec son débruitage (refaite
quand on change un débruitage) et la base calculée (refaite quand on change sa force). Tout le reste est instantané.
« Mémoriser A / B / C » garde l'état des curseurs, « Côte à côte » montre les mémos ensemble. L'aperçu (en
JavaScript) et la pleine résolution (en Python) utilisent les mêmes formules : `tests/test_tune_js.py` vérifie qu'ils
donnent la même image à 1/255 près. Deux bases ne se cumulent plus (par gaz puis doré, par exemple) : le réglage fin
donne la touche finale. L'aplanissement du fond est passé à l'étape P6N, où il a sa place (c'est une correction du
fond, pas une couleur).

**Projets et presets d'avant** : à l'ouverture, les réglages des anciennes étapes de couleur sont convertis vers la
nouvelle étape, qui passe « à refaire » avec un message qui le dit (le rendu peut différer un peu : la saturation de
Siril et le contraste local de l'ancienne P8 sont remplacés par leurs curseurs du réglage fin).

### Séparation des gaz (filtre LP)

L'Hα et l'OIII n'ont pas les mêmes besoins : l'OIII est plus faible et plus bruité, l'Hα supporte du contraste.
- **Hα** = canal rouge ; **OIII** = moyenne du vert et du bleu, **moins la part d'Hα qui s'y mêle** (mesurée sur les
  zones où l'Hα domine). Sans ce retrait, les deux gaz se superposent partout et deux couleurs opposées (rouge et
  turquoise) se mélangent en gris ou blanc.
- **Débruitage de l'OIII avant son gain**, adapté à P4 : la force proposée baisse quand P4 était fort (P4 à 0,8 →
  0,2), et une alerte signale un débruitage cumulé trop fort (risque d'aspect « plastique »). Les deux gaz traités
  sont montrés en noir et blanc sous le résultat appliqué.
- Sans poses LP (ou en mode C avec le large bande), la base par gaz est indisponible. En mode A (LP et large bande
  mélangés), la séparation est moins nette : l'appli le signale.

## Ciel du lieu (Bortle) et signature

- **Classe de Bortle** (S1) : le lieu est lu dans les en-têtes des poses (SITELAT / SITELONG). S1 donne un lien
  vers la carte de pollution lumineuse centrée sur ce lieu ; la classe saisie est retenue pour ce lieu (à 5 km près)
  et reproposée aux projets suivants. Elle figure dans la fiche technique (ligne « Ciel ») et oriente les conseils
  de filtre (en Bortle 6 et plus, le bi-bande LP porte l'essentiel du signal d'une nébuleuse).
- **Qualité du ciel mesurée** (S4, case cochée par défaut) : photométrie de quelques poses brutes IRCUT par session
  (8 au plus, réparties sur la nuit). Le piédestal du capteur (mot-clé `BIAS` écrit par le Seestar) est retiré, les
  étoiles du catalogue Gaia DR3 (requête Internet, gardée en cache dans le projet) sont retrouvées sur la pose, leur
  photométrie donne le point zéro, d'où la brillance du fond en mag/arcsec² (l'unité des SQM), ramenée au zénith,
  et une classe de Bortle approximative (± 0,3 mag). Un graphique montre le ciel au fil de la nuit ; les poses
  voilées (nuages, buée : le point zéro s'effondre), basses, prises au crépuscule ou Lune levée sont écartées et
  signalées. La mesure est comparée à la classe saisie en S1 et reportée dans la fiche technique. Les poses LP
  (bi-bande) ne se comparent pas à un SQM et ne sont pas mesurées. Hors ligne, la mesure est simplement sautée.
- **Signature** (P12) : nom de l'objet et signature posés sur le JPEG de partage, et au choix sur les JPEG HD.
  Position, taille et opacité réglables ; la signature est retenue pour les projets suivants. Le FIT et le TIFF ne
  sont jamais signés, et les contrôles de correspondance des exports se font sur l'image vierge.

## Poids des poses à l'empilement (S3)

Choix du poids de chaque pose : bruit du fond (historique), nombre d'étoiles, finesse des étoiles, ou aucun. Une
pose voilée a un fond plus sombre, donc moins bruité : pondérée par le bruit, elle pèserait plus lourd que les
bonnes. Quand le tri de S2 a vu des voiles, « nombre d'étoiles » est proposé d'office (les mesures viennent de
l'alignement, sans calcul en plus). En mode B, Siril ne pondère pas les sélections de poses (plantage connu).

## Partir d'une image déjà empilée

« Nouveau projet » → onglet « Partir d'une image empilée » : un stack du Seestar (`Stacked_…fit`), d'un autre logiciel
(Siril, DSS…) ou d'un ancien projet. « Analyser » lit son en-tête (taille, couleur, nombre de poses et intégration,
filtre, appareil, date, lieu, piédestal, astrométrie) ; le projet créé saute l'inventaire, l'alignement et
l'empilement et reprend à la mesure du stack (S4, facultative) puis au cadrage (P0). L'image est copiée dans le projet
en 32 bits flottants (l'original n'est jamais modifié) ; le piédestal du capteur (BIAS des stacks du Seestar) est
retiré, sinon il fausse la calibration des couleurs et le fond. La qualité du ciel n'est pas mesurée (il faut les
poses brutes) ; la classe de Bortle du lieu est reprise si elle est connue.

## Ciel des prochaines nuits

Sur la page d'accueil et par le bouton « Ciel » : pour les 7 nuits à venir, la couverture nuageuse pendant la nuit
noire (Soleil sous −18°, heure par heure), le temps d'observation possible et ses créneaux (heures à 5 % de nuages au plus, soit un ciel dégagé à 95 % ; seuil réglable dans Réglages), la Lune (part éclairée, heures de
présence), le vent et le risque de buée, et le **prochain soir favorable**. Note sur 100 dominée par la durée de ciel
dégagé ; « favorable » à partir de 75. Prévisions Open-Meteo (gratuit, sans compte, gardées une heure) pour la ville
saisie dans Réglages (« Ville pour les prévisions du ciel » ; « Buc, Yvelines » lève les homonymes), sinon pour le
dernier lieu d'observation connu. Fiable à 2-3 jours, tendance au-delà (cartes estompées). La note ne juge ni la
turbulence ni la transparence. Hors ligne, le panneau l'indique et le reste de l'appli fonctionne.

## Mes travaux (exploration)

Le bouton « Mes travaux » (barre du haut, ou page d'accueil) ouvre une galerie des travaux terminés : une carte par
cible (image colorisée, lieu, date, nombre de traitements, présence d'une fiche), une recherche par cible ou lieu,
puis pour chaque traitement ses images finales (colorisée, naturelle, stack brut, partage ; la dernière version
d'abord), sa fiche PDF affichée dans la page, ses notes et un bouton qui ouvre le dossier. Visionneuse plein écran
(flèches du clavier). Dossier exploré : « Dossier des travaux terminés » dans Réglages, sinon
`<racine>\FINAUX TRAITES` s'il existe, sinon la racine. Seuls les dossiers rangés par l'appli sont affichés, pas les
anciens `CIBLE_combined\keep` ; tous les traitements d'un même objet sont réunis sur sa carte, même sous un autre nom
de catalogue (C34 = NGC 6960, Sh2-132 = SH2-132), le plus récent en couverture. Lecture seule, sauf « Ranger par
objet » : les vignettes sont gardées dans un cache à part.

### Rangement : un dossier par objet

```
FINAUX TRAITES\
  NGC 6960\
    2026-09-16 au 2026-09-21 - Buc\        ← premier traitement
    2026-09-16 au 2026-09-21 - Buc - v2\   ← nouveau traitement des mêmes nuits
    2027-08-10 - Buc\                      ← nouvelles nuits
```

« Finaliser le travail » range chaque nouveau travail dans le dossier de son objet (créé s'il n'existe pas), à côté
des précédents : rien n'est écrasé. Pour les mêmes nuits, le lieu du premier travail est repris (le géocodage
d'internet peut répondre « Buc » une fois et « Le Chesnay-Rocquencourt » la suivante pour le même jardin).
« Ranger par objet… » (dans Mes travaux) passe les dossiers de l'ancien rangement à plat (« Cible - Lieu - date »)
dans ce rangement : il montre d'abord la liste, puis déplace les dossiers tels quels (même disque : instantané) ; rien
n'est copié, supprimé ni écrasé, les anciens `_combined\keep` ne sont pas touchés, et la liste des déplacements est
gardée dans `_rangement_<date>.txt`. En ligne de commande : `python -m app.ranger` (aperçu) puis
`python -m app.ranger --appliquer`.

### Publier « Mes travaux » sur le web

« Publier le site… » (dans Mes travaux) fabrique un site de fichiers : une page d'accueil par cible, la page de chaque
cible avec ses images (colorisée, naturelle, stack brut ; redimensionnées à 2560 px pour le web), une visionneuse et
la fiche PDF. Jamais de FIT, de TIFF ni de NOTES. Dossier : `<racine>\site_galerie` (réglable : `site_dossier`).
« Fabriquer et voir en local » l'ouvre dans le navigateur ; « Publier sur GitHub » l'envoie sur un dépôt (branche
main) que GitHub Pages sert gratuitement (`https://<compte>.github.io/<dépôt>/`) : le PC peut rester éteint, l'appli
n'est jamais exposée. Préparer une fois : créer le dépôt vide sur GitHub, coller son adresse, publier, puis
Settings → Pages → branche main, dossier racine. Les publications suivantes ne renvoient que ce qui a changé ; si le
dépôt a été modifié ailleurs (autre PC, page GitHub), la publication repart de la version en ligne au lieu d'être
refusée.

## Finaliser le travail

Sur les pages Export (P12) et Fiche (P13), « Finaliser le travail » ouvre un récapitulatif : nom du dossier final
(nom technique - lieu - date de la nuit, modifiable ; rangé dans le dossier de l'objet, à côté de ses travaux
précédents, dans `FINAUX TRAITES` s'il existe ou dans le dossier réglé), fichiers gardés (fiche PDF, finales colorisée et naturelle,
stack brut, JPEG de partage, TIFF, FIT final, NOTES.md), ce qui sera supprimé et la place libérée. Rien ne se fait
sans cocher la confirmation. Les fichiers sont copiés et vérifiés **avant** toute suppression ; puis le dossier de
travail du projet et les poses calibrées intermédiaires (`_calibrees`) sont supprimés. Les poses d'origine
(lights, darks, flats, offsets) ne sont jamais touchées. Les fichiers finaux portent le nom technique (NGC7000_…).

## Contrôles automatiques

Chaque résultat porte un badge « ✓ contrôles » ou « ⚠ n alertes » ; les alertes s'affichent en orange sous
l'aperçu, avec ce qu'elles veulent dire. Ce sont des mesures, toujours faites de la même façon :

| Étape | Contrôle |
|---|---|
| P0 recadrage | l'objet principal ou une étoile très brillante coupé par le cadre ; bords d'alignement restants |
| P1 | fond retiré : amplitude, part qui n'est pas un simple dégradé (structures : du signal part peut-être avec le fond) |
| P3 / P4 / P10 | évolution du grain du fond (un débruitage qui ne débruite pas est signalé) ; P10 : débruitage cumulé fort quand P4 avait déjà baissé le grain de plus de 60 % (forces proposées plus basses) |
| P5 étirement | fond mal neutralisé, noir écrasé (signal faible perdu) |
| P6N noirs | part des zones faibles tombées au noir, noir écrasé |
| P7 / P9 (mode B), S3B | étoiles doublées ou décalées entre deux calques ou deux appareils |
| P7T, P9 | `controle.py` : neutralité du fond, régularité, écrêtage, exactitude de la fusion |
| P8 couleurs | débruitage cumulé fort sur l'OIII (P4 + gaz), zones poussées au maximum, fond écrasé au noir (si le fond n'est pas protégé), grain du fond qui augmente nettement |
| P12 export | JPEG conforme à la version choisie, naturelle et colorisée non interverties, bande vide sur un bord, profil sRGB |

Ils ne jugent pas l'esthétique : le choix entre deux rendus reste le tien.

## Différences avec le plugin

- Pas d'agent de contrôle indépendant : `controle.py` tourne automatiquement (image naturelle, fusion,
  retouches, export) et ses alertes s'affichent sous les aperçus. Le jugement visuel reste le tien.
- La fiche PDF ne fait pas de recherche : tu écris les textes, ou tu les demandes à Claude (faits sourcés)
  et tu les colles. La fiche technique, elle, est remplie depuis le projet.
- Les calculs simples se font en Python plutôt qu'en PixelMath (neutralisation du fond, correction S50 Pro,
  fusion en écran, couleur des étoiles), avec les mêmes formules, ce qui évite les pièges `pm` 0–1, `rgbcomp`
  et `stat`. Les scripts du plugin sont copiés dans `app\scripts` : si tu les mets à jour dans le plugin,
  recopie-les ici.
- Pas encore : DBXtract et palettes narrowband (cuivre et bleu, HOO), halo d'étoile marquante, HDR.

## Remerciements

Certaines idées de cet atelier viennent du travail d'autres passionnés, que je remercie chaleureusement :
- **AstroWizard**, pour l'ordre des étapes du post-traitement et sa façon de les enchaîner ;
- **COSMO**, pour le tri des poses selon le fond de ciel et les cartes de mesure du stack (FWHM, S/N).

Aucun code de ces projets n'est repris ici : ce sont leurs idées qui m'ont inspiré.

## Développement

Voir `ARCHITECTURE.md` (organisation du code, ajout d'une étape, annulation, tests).
Tous les tests : `python tests/run_all.py` (≈ 6 min, faux Siril + navigateur) ; après une petite modification :
`python tests/run_all.py --rapide`. Dépendances des tests : `pip install -r requirements-dev.txt` puis
`playwright install chromium`.

## Licence

Atelier astro est un logiciel libre, distribué sous licence **GNU GPL version 3 ou ultérieure** (GPL-3.0-or-later, voir `LICENSE`) : tu peux
l'utiliser, l'étudier, le modifier et le redistribuer ; toute version modifiée que tu redistribues doit rester
sous la même licence, avec son code source.

Les polices du dossier `app/fonts` (DejaVu, Carlito) gardent leurs propres licences libres, voir `app/fonts/LICENCES.txt`.
