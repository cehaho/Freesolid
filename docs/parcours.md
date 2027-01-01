# Parcours de pièces réelles

Chaque pièce est construite entièrement à la souris, dans l'interface,
en 1366 × 768. Chaque accroc est noté puis corrigé, ou laissé avec une
raison. Branche `parcours`.

## 1. Équerre percée

Profil en L sur le Plan de face (60 × 40, épaisseur 8), extrusion de
40 mm, deux trous de 6 mm dans l'aile, congé de 5 mm à l'angle intérieur.

| # | Accroc | Suite |
|---|---|---|
| 1 | « Nouvelle pièce » remplace la pièce en cours sans rien demander, modifications perdues. | **Corrigé** : nouveau, ouvrir, nouvel assemblage et récents demandent confirmation si le document a changé depuis son enregistrement (`document_status`). |
| 2 | Le premier clic sur l'origine ne s'y accroche pas : le profil flotte (2 degrés de liberté de trop). | **Corrigé** : l'origine est un point d'accrochage, et le moteur pose une coïncidence avec le point racine (lignes, arcs, centres de cercle). |
| 3 | Panneau Extrusion : le focus va sur la liste « Borgne », pas sur la profondeur. | **Corrigé** : focus sur la première valeur à taper. |
| 4 | Perçage : la face choisie est ignorée ; il faut d'abord une esquisse de cercles. | **Corrigé** : ligne « Positions », chaque clic sur la face pose un centre ; le moteur crée l'esquisse et le perçage d'un coup. |
| 5 | La barre d'icônes contextuelle reste par-dessus quand une commande s'ouvre. | **Corrigé**. |
| 6 | Le message d'un aperçu raté reste après un aperçu réussi. | **Corrigé**. |
| 7 | Le focus sur une valeur ne la sélectionne pas : « 5 » tapé sur « 3 » donne 35. | **Corrigé** : la valeur est sélectionnée. |
| 8 | Une fonction refusée par le moteur ferme le panneau : la saisie est perdue. | **Corrigé** : le panneau revient avec les valeurs saisies. |
| 9 | Barre d'état sur deux lignes avec un message long. | **Corrigé** : une ligne, texte abrégé, entier au survol. |
| 10 | Le message garde « (BRep_API: command not done) ». | **Corrigé** : ce générique du modeleur n'est plus recopié. |
| 11 | Après un refus puis une réussite, l'erreur rouge reste affichée. | **Corrigé** : une opération réussie l'efface. |
| — | Deux onglets sur le même serveur partagent le même document. | Voulu (un document par processus) ; à afficher un jour. |
| — | Les symboles de relations (H, V) se chevauchent sur deux segments proches. | **Corrigé** : comme dans les modeleurs courants, chaque symbole se pose à côté de son entité sans rien couvrir — s'il tombe sur un autre symbole, un trait de l'esquisse, une ligne ou une étiquette de cote, il glisse le long de l'entité, change de côté, puis s'éloigne ; sans place libre, il prend celle qui gêne le moins. |
| — | Entrée applique la valeur puis une seconde Entrée valide. | Voulu : on voit l'aperçu avant de valider. |

## 2. Boîtier

Rectangle par le centre 100 × 60 sur le Plan de dessus, coté ; extrusion
de 40 mm ; congés de 8 mm sur les quatre arêtes verticales ; coque de
2 mm ouverte sur le dessus ; chanfrein de 1 mm sur le bord extérieur.

| # | Accroc | Suite |
|---|---|---|
| 12 | Le rectangle par le centre n'est pas tenu par son centre (4 degrés de liberté au lieu de 2), et il coûte quatre Ctrl+Z (un par côté). | **Corrigé** : `sketch_add_rectangle`, une seule opération ; centré sur l'origine, ses coins y restent symétriques (selftest p42). |
| 13 | La barre d'icônes contextuelle passe par-dessus la boîte d'orientation. | **Corrigé**. |
| 14 | Après une reconstruction, la barre d'état cite encore « sél. 4 arête(s) ». | **Corrigé**. |
| 15 | Pendant l'aperçu de la coque, la face choisie reste orange et cache l'ouverture. | **Corrigé** : la face choisie s'estompe avec la pièce. |
| 16 | Juste après l'ouverture d'un panneau, Entrée ne valide pas : le premier aperçu marquait le champ comme modifié (tous les panneaux). | **Corrigé**. |
| — | La cote verticale recouvre le symbole « V » du côté coté. | **Corrigé** : comme dans les modeleurs courants, chaque symbole se pose à côté de son entité sans rien couvrir — s'il tombe sur un autre symbole, un trait de l'esquisse, une ligne ou une étiquette de cote, il glisse le long de l'entité, change de côté, puis s'éloigne ; sans place libre, il prend celle qui gêne le moins. |
| — | Les flèches gauche/droite tournent autour de l'axe vertical de l'écran : douze appuis montrent la pièce par-dessous. Une rotation autour de l'axe Z de la pièce serait plus naturelle. | À discuter. |
| — | Sélectionner une arête cachée oblige à tourner la vue (pas de vue isométrique arrière dans la boîte d'orientation). | À discuter : vues isométriques des quatre coins. |
| ✓ | Le chanfrein d'une arête suit toute la chaîne tangente (côtés et arrondis). | Bon comportement. |

## 3. Arbre étagé

Demi-profil sur le Plan de face (Ø 24 sur 30 mm, Ø 16 sur 40 mm), révolution
autour de l'axe vertical de l'esquisse ; gorge de circlip par un rectangle
de 2 × 1,5 mm et un enlèvement par révolution ; chanfrein de 1 mm au bout.

| # | Accroc | Suite |
|---|---|---|
| 17 | Esquisse sur un plan qui traverse la pièce : le solide cache les traits (ils étaient « devant », mais la pièce, transparente pour l'aperçu, était dessinée après). | **Corrigé** : les traits, cotes et points d'esquisse passent dans la même passe, devant la pièce. |
| 18 | Un trait vertical traverse chaque cylindre : la couture interne du noyau, tracée comme une arête. | **Corrigé** : les arêtes de couture ne sont plus tracées (selftest p43) ; les ids des autres restent ceux du noyau. |
| 19 | Titre de panneau coupé (« Enlèvement par r… »). | **Corrigé** : il passe sur deux lignes. |
| — | Sur une petite entité, les symboles H/V recouvrent tout le tracé. | **Corrigé** : comme dans les modeleurs courants, chaque symbole se pose à côté de son entité sans rien couvrir — s'il tombe sur un autre symbole, un trait de l'esquisse, une ligne ou une étiquette de cote, il glisse le long de l'entité, change de côté, puis s'éloigne ; sans place libre, il prend celle qui gêne le moins. |
| — | Après la première fonction, la vue n'est pas recadrée sur la pièce (F le fait). | À discuter : cadrer automatiquement après la première fonction. |
| — | Positionner exactement un profil (la gorge) demande de le coter ; pas de cote entre un point et l'origine testée ici. | À vérifier au prochain parcours. |

## 4. Bride

Disque Ø80 × 12 sur le Plan de dessus, moyeu Ø40 jusqu'à 32 mm, alésage
Ø20 débouchant, un trou Ø8 sur un cercle de perçage de 60 répété six fois
autour de l'axe Z, puis une nervure triangulaire (16 × 16, épaisseur 6,
plan milieu) sur le Plan de face et sa symétrique par le Plan de droite.

| # | Accroc | Suite |
|---|---|---|
| 20 | Perçage : un clic au centre du moyeu pose le trou à 2 mm du centre ; rien n'aimante la position. | **Corrigé** : le moteur envoie le centre exact des arêtes circulaires ; un clic de position s'y aimante (et aux sommets) à moins de 12 px, dans le plan de la face (selftest p43). |
| 21 | L'outil Cotation ignore l'origine : cercle puis origine donne un Ø, pas la distance. | **Corrigé** : l'origine se sélectionne et se cote ; un cercle coté contre un point se prend par son centre. |
| 22 | Pas de relation horizontale / verticale entre deux points (centre de trou et origine). | **Corrigé** : proposée dès que deux points sont sélectionnés, origine comprise. |
| 23 | Seules les cotes alignées existent : impossible de placer un sommet à 20 mm en X et 12 mm en Y de l'origine. | **Corrigé** : entre deux points, un 3e clic pose la cote, avec aperçu ; à côté : verticale, dessus ou dessous : horizontale, entre : alignée (selftest p44). |
| 24 | Les cotes s'empilent au même endroit et cachent la pièce ; elles ne restent pas où on les pose. | **Corrigé** : le clic de pose devient le décalage de la ligne de cote, gardé par la pièce et sauvé avec elle. |
| 25 | Répétition ou symétrie après avoir cliqué une fonction dans l'arbre : la case « Fonctions à répéter » reste vide. | **Corrigé** : la fonction présélectionnée remplit la case (répétitions, symétrie, réseau variable) ; à 3 fonctions et plus, la case dit « fonctions », plus « profils ». |
| — | La barre d'icônes de la face restait au milieu d'une esquisse ouverte et prenait les clics. | **Corrigé** sur `qualite` (smoke de la PR #90). |
| — | L'esquisse d'un perçage reste « sous-contrainte » : son rayon, piloté par le diamètre du perçage, n'est pas coté. | **Corrigé** : comme dans les modeleurs courants, l'esquisse d'un perçage ne fixe que les positions ; le rayon de ses cercles, tenu par le diamètre du perçage, ne compte plus comme libre. Centres cotés, elle est totalement contrainte (selftest p41). |
| 26 | Une cote déjà posée ne se déplace pas à la souris. | **Corrigé** : avec l'outil Sélectionner, on glisse son étiquette ; elle reste sous le curseur, la valeur ne change pas, Ctrl+Z annule (`sketch_place_dim`). |
| 27 | Cotation incomplète : pas de rayon d'un cercle, pas de cercle + ligne, et la longueur d'une ligne oblique toujours alignée. | **Corrigé** — l'outil Cotation choisit d'après ce qu'on clique : une ligne → sa longueur (le clic de pose choisit horizontale, verticale ou alignée, avec aperçu) ; un cercle → Ø, un arc → R, un cercle puis son centre → R ; deux points → H/V/alignée ; point + ligne → distance ; deux lignes → distance si parallèles, sinon angle ; cercle + point, ligne ou cercle → depuis son centre (selftest p44). |
| — | Traits d'esquisse définis (clairs) peu contrastés sur une face claire. | **Corrigé** : quand les traits sont plus clairs que la pièce (thème sombre), chacun porte un liseré couleur du fond, comme le halo des étiquettes de cote ; lisible sur la face comme sur le fond. Thème clair inchangé (traits sombres). |
| 28 | Étiquettes de cote en gros pavés gris, flèches en V épaisses. | **Corrigé** : texte seul de 12 px, net, halo du fond ; pointes pleines et fines ; l'étiquette se place à côté de sa ligne. |
| 29 | La cote d'angle faisait pivoter les lignes quand on les cliquait dans le sens horaire, et se dessinait au point de rencontre, parfois loin d'elles. | **Corrigé** : lignes ordonnées dans le sens trigonométrique (selftest p44 : rien ne bouge) ; l'arc passe là où on a cliqué la 2e ligne, attaches si besoin, et se glisse comme les autres cotes. |

## 5. Raccord carré → rond, coudé

Carré 60 × 60 sur le Plan de dessus et cercle Ø40 sur un plan de référence
à 50 mm, lissage ; creux de 2 mm par lissage-enlèvement des profils
projetés et décalés (la coque échoue, voir 33) ; tube coudé par balayage
d'un anneau R20/R18 le long d'un chemin en L de 40 × 50 arrondi à R20.

| # | Accroc | Suite |
|---|---|---|
| 30 | Saisie au clavier pendant le tracé : l'aperçu reste affiché après la pose, et les valeurs tapées ne deviennent pas des cotes (esquisse sous-contrainte). | **Corrigé** : l'aperçu disparaît ; largeur, hauteur, longueur ou rayon tapés deviennent des cotes. |
| 31 | Plan de référence : aucun aperçu avant de valider. | **Corrigé** : le moteur pose le plan dans une transaction annulée et renvoie sa position ; le client l'affiche en translucide (selftest p45). |
| 32 | Sans solide, le plan de référence validé tombe sous la barre de retour, grisé. | **Corrigé** : un plan, un axe ou un point de référence se range comme une esquisse libre. |
| 33 | Coque sur le lissage carré → rond : échec, message brut du modeleur en anglais. | **Limite du noyau** (arête vive qui devient tangente) ; **message clair** qui donne le contournement : enlèvement par lissage des profils décalés. |
| 34 | Décaler des arêtes projetées : les originaux restent dans le profil. | **Corrigé** : option « Originaux en construction », cochée d'office pour des arêtes projetées. |
| 35 | Décaler : le côté dépend de l'ordre des arêtes (cercle vers l'intérieur, carré vers l'extérieur), sans aperçu. | **Corrigé** : contour fermé vers l'extérieur par défaut, « Inverser le côté » vers l'intérieur, aperçu de la copie (selftest p17). |
| 36 | Congé d'esquisse et polygone : boîte système `prompt()` ; dans le navigateur intégré elle se ferme d'office et le congé est perdu sans message. | **Corrigé** : panneau d'outil (Rayon, Nombre de côtés), l'outil reste actif pour plusieurs coins. |
| 37 | Congé d'esquisse : les cotes des deux lignes disparaissent. | **Corrigé** : le coin reste en point de construction, les cotes s'y rattachent, le rayon est coté (selftest p17). |
| 38 | Esquisse rééditée : la vue ne cadre que la pièce, le haut du chemin est hors écran. | **Corrigé** : la vue englobe le contenu de l'esquisse à l'ouverture. |
| 39 | « Esquisse fermée — contour ouvert » : fermée et ouvert dans la même phrase. | **Corrigé** : « Esquisse terminée — profil non fermé… ». |
| — | Rayons de deux cercles concentriques : étiquettes superposées. | **Corrigé** : comme les longueurs, une cote de rayon ou de diamètre se pose là où on clique et se glisse autour du cercle (l'angle est gardé avec la pièce) ; sans pose, les cercles de même centre partent dans des directions décalées (selftest p44). |
| — | L'anneau du haut (2 mm) est difficile à viser ; pas de vue de dessous dans la barre (Ctrl+6 marche). | **Corrigé** : sur une face, une arête ne gagne que si le curseur est presque sur son trait (3 px ; 8 px sur le fond) — l'anneau mince se vise sur presque toute sa largeur. La barre de vue porte « Orientation de la vue », qui ouvre sous elle la boîte des vues standard, dessous compris (comme la touche Espace). |

## 6. Support à nervure

Semelle 80 × 50 × 6 sur le Plan de dessus, paroi 80 × 6 de 40 mm sur
son bord arrière, nervure de 6 mm (une ligne sur le Plan de droite),
deux perçages de 6 mm cotés à ± 25 / − 10 de l'origine, congés R5 sur
les coins avant, puis la paroi passée à 50 mm (tout suit).

| # | Accroc | Suite |
|---|--------|-------|
| 40 | Esquisse sélectionnée dans l'arbre (celle des positions d'un perçage), puis bouton Esquisse : une nouvelle esquisse demande un plan au lieu de rouvrir la sélectionnée. | **Corrigé** : comme dans les modeleurs courants, Esquisse rouvre l'esquisse choisie dans l'arbre (le même geste que « Modifier » de son panneau, qui se ferme). |
| 41 | Réseau linéaire de la nervure : refusé (« pas une fonction additive ou soustractive »). | **Corrigé** : la nervure est maintenant une fonction additive dont le moteur pose la forme et la matière ajoutée ; réseaux linéaire et circulaire, symétrie et répétition pilotée par esquisse la répètent comme un bossage, et les copies suivent sa réédition (selftest p164). Une nervure d'un fichier plus ancien garde l'ancien rangement : la recréer pour la répéter. |

## 7. Capot coqué

Rectangle centré 100 × 60 sur le Plan de dessus, extrudé de 30 mm ;
congés R10 sur les quatre arêtes verticales, coque de 2 mm ouverte
par-dessous ; bossage Ø16 × 10 sur le dessus, sa symétrie par le Plan
de droite, chanfreins de 1 mm en tête des bossages ; une fente de la
paroi avant répétée 5 fois au pas de 8 mm, puis le bloc passé à 40 mm
(tout suit).

| # | Accroc | Suite |
|---|--------|-------|
| 42 | Panneau Coque ouvert, curseur dans l'Épaisseur : Ctrl+6 ne fait rien ; la face cliquée ensuite est celle du dessus, et la coque s'ouvre du mauvais côté. | **Corrigé** : comme dans les modeleurs courants, Ctrl+1…8 (vues standard, normal à) marchent même le curseur dans un champ — une saisie ne s'en sert jamais. |
| 43 | Fonction cliquée dans l'arbre, puis Symétrie : « Fonctions à répéter » reste vide (seul le repli « la dernière » sauvait le résultat). | **Corrigé** : ouvrir une commande efface les cotes affichées mais garde la fonction choisie, que le panneau prend d'emblée (répétitions, symétrie). |

## 8. Flasque tournée

Profil en L sur le Plan de face — moyeu Ø20…40 de 25 mm, flasque
Ø100 de 8 mm — tourné autour de l'axe vertical ; un perçage Ø6 sur la
flasque répété 6 fois autour de l'axe, congé R3 au pied du moyeu, puis
le moyeu coté à 35 mm dans l'esquisse rééditée (tout suit).

| # | Accroc | Suite |
|---|--------|-------|
| 44 | Congé au pied du moyeu : l'arête ne se clique que sur ses côtés ; de face, c'est l'arête voisine (le haut de la flasque, à quelques pixels) qui prend la sélection, ou la face entière. | **Corrigé** : sur une face, l'arête retenue est la première de cette face sous le curseur, plus seulement la première trouvée. |
| 45 | Face de la flasque cliquée, puis Perçage : le panneau redemande les centres des trous. | **Corrigé** : comme dans les modeleurs courants, le point cliqué sur la face présélectionnée devient la première position (aimanté comme un clic dans le panneau). |

## 9. Bielle

Deux cercles (R20 à l'origine, R12 à 80 mm) reliés par deux lignes
tangentes, arcs intérieurs ajustés, esquisse totalement contrainte ;
extrusion de 10 mm plan milieu, perçages Ø16 et Ø8 aux centres des
bossages (face cliquée puis Perçage), allègement en rainure de 5 mm de
profondeur, puis l'entraxe passé à 90 mm.

Vérifié dans SolidWorks (par son API) : un point accroché au quadrant
d'un cercle y garde « Coïncidente » et « Verticale » avec le centre — la
tangence ajoutée ensuite ne le fait pas glisser. FreeSolid fait de même :
pas d'accroc.

| # | Accroc | Suite |
|---|--------|-------|
| 46 | Petit arc glissé dans l'esquisse : l'ancien tracé (ligne, bout d'arc) reste dessiné sous le nouveau, même après un rechargement. | **Corrigé** : la forme 3D de l'esquisse ouverte, recalculée à la fermeture seulement, ne se dessine plus pendant son édition. |
| 47 | Face cliquée puis Esquisse : un gros point bleu au milieu de l'esquisse — la flèche pour tirer la face, vue de face. | **Corrigé** : la flèche part avec la sélection de la face. |
| 48 | Esquisse neuve quittée par ✗ : elle reste, vide, dans l'arbre. | **Corrigé** : la pile d'annulation de FreeCAD est bornée (20 pas) ; pleine, le compte ne bougeait plus et rien n'était défait. Les pas défaits sont ceux de la session d'esquisse, puis sa création (selftest p79). |
| 49 | Entraxe passé de 80 à 90 : le perçage du petit bossage reste à 80. | **Corrigé** : comme dans les modeleurs courants, un centre aimanté au centre d'un bossage y reste lié et le suit (selftest p168). |

## 10. Plaque de base

Rectangle par le centre 120 × 80 sur le Plan de dessus, coins arrondis
(congé d'esquisse R10), extrusion de 12 mm ; perçage lamé Ø9 / Ø15
prof. 6 au centre d'un arrondi (le clic s'y aimante), répétition linéaire
2 × 2 (100 × 60) ; rainure par le centre 50 × 16 sur l'origine, enlevée
sur 6 mm ; chanfrein de 1 sur le contour du dessus (arêtes tangentes
prises d'un clic). Puis la largeur passée à 140 : le lamage suit
l'arrondi (#285), les copies gardent leur pas de 100 — comme dans les
modeleurs courants.

| # | Accroc | Suite |
|---|--------|-------|
| 50 | Congé d'esquisse : un clic sur le sommet du coin est pris pour une première ligne ; il faut cliquer les deux lignes. | **Corrigé** : un clic sur le sommet où deux lignes se joignent arrondit (ou chanfreine) le coin ; les deux lignes restent possibles. |
| 51 | Rainure par le centre posée sur l'origine, à l'horizontale : aucune relation, 5 degrés de liberté au lieu de 2, pas d'axe. | **Corrigé** : les deux outils de rainure gardent leurs accrochages (centres des bouts, milieu, axe horizontal ou vertical) et tracent une ligne d'axe entre les centres (selftest p169). |
| 52 | Congé, chanfrein : une face cliquée est remplacée par l'arête cliquée ensuite, et un second clic sur la face ne la retire pas. | **Corrigé** : comme dans les modeleurs courants, arêtes et faces se mélangent dans la zone ; un second clic retire l'une ou l'autre. Création, réédition et rejeu les prennent ensemble (selftest p170). |
| 53 | Répétition linéaire : la direction 2 n'a pas de flèche dans la vue. | Laissé : la vue n'a qu'une poignée de glisser à la fois ; le pas se règle dans le panneau. |
| — | Esquisse de la rainure nommée Esquisse3 (Esquisse2 est celle des positions du perçage). | Voulu : comme dans les modeleurs courants. |

## 11. Palier à semelle

Semelle 100 × 15 sur le Plan de face, milieu du bas sur l'origine,
extrudée en plan milieu sur 50 ; arche (deux lignes, arc tangent R22,
centre à 45 au-dessus de l'origine) extrudée en plan milieu sur 30 ;
alésage Ø25 à travers tout, le clic s'aimante au centre de l'arc ; trou
de fixation Ø9 sur la semelle, placé à X = −40 dans son esquisse de
positions, puis symétrie par le Plan de droite ; congé R3 sur le raccord
de l'arche. Puis la semelle passée à 60 de profondeur : trous, symétrie
et congé suivent — comme dans les modeleurs courants.

| # | Accroc | Suite |
|---|--------|-------|
| 54 | Perçage : la position cliquée ne se cote pas pendant la fonction ; il faut valider, puis éditer l'esquisse de positions pour la coter. | **Corrigé** (#292) : comme dans les modeleurs courants, chaque position montre ses deux coordonnées dans le plan de la face ; une valeur tapée devient une cote de l'esquisse de positions (selftest p171). |

## 12. Poignée

Trajectoire en U sur le Plan de face — deux lignes de 40, arc tangent
R30, pieds symétriques par une ligne d'axe et à hauteur de l'origine ;
profil Ø10 sur le Plan de dessus, au pied gauche ; balayage ; deux
embases Ø16 de 4 mm sous les pieds (le centre s'aimante au bord du
tube) ; perçage Ø5 borgne de 10 dans une embase, coordonnées tapées,
puis symétrie par le Plan de droite. Puis les jambes passées à 50 :
balayage, embases, trous et symétrie suivent — comme dans les
modeleurs courants.

| # | Accroc | Suite |
|---|--------|-------|
| 55 | Outil Ligne : la touche A ne passe pas en arc tangent depuis le dernier point ; elle quitte la polyligne et ouvre l'Arc 3 points. | **Corrigé** (#301) : comme dans les modeleurs courants, A passe en arc tangent depuis le bout de la polyligne ; l'arc posé, la ligne reprend ; A de nouveau revient à la ligne. |
| 56 | Arc tangent : pas d'aperçu pendant le tracé ; la console répète « Buffer size too small for points data ». | **Corrigé** (#296) : three (0.163 et après) n'agrandit pas un tampon réécrit en place ; l'aperçu reçoit une géométrie neuve à chaque mouvement. |
| 57 | Profil sur le Plan de dessus : le centre ne s'accroche pas à l'extrémité de la trajectoire (une autre esquisse) ; il faut une relation et une cote. | **Corrigé** (#300) : les sommets des esquisses visibles faites avant, posés dans le plan, accrochent ; le point y est lié par une référence (selftest p173). |
| 58 | Balayage : le panneau s'ouvre avec un message d'erreur rouge avant tout choix. | **Corrigé** (#299) : tant qu'une zone de sélection est vide, le message guide au lieu d'être une erreur — pour toutes les commandes. |
| 59 | Après le balayage, la trajectoire reste à la racine de l'arbre, visible, « Utilisée par : libre » ; seul le profil se range sous Balayage1. Visible, sa ligne prend les clics sur les embases. | **Corrigé** (#295) : comme dans les modeleurs courants, toutes les esquisses d'un balayage ou d'un lissage se rangent sous lui (selftest p172). |
| 60 | Outil Diamètre : la cote se pose au clic sans demander sa valeur (l'outil Cotation la demande) ; le chiffre tapé ensuite est perdu. | **Corrigé** (#297) : Diamètre, Longueur d'arc et Angle à l'axe ouvrent la saisie de valeur, comme Cotation. |
| 61 | Perçage en cours : un clic sur une ligne d'esquisse visible ferme le panneau et ouvre les propriétés de l'esquisse ; la saisie est perdue. | **Corrigé** (#294) : une commande qui ne prend pas d'esquisse les traverse ; le clic va à la face derrière, le panneau reste. |
| 62 | Face cliquée puis Perçage : la position venue de la face n'a pas ses champs X / Y (#292) ; un clic dans le panneau les a. | **Corrigé** (#298) : la position porte la normale de la face ; ses champs X / Y s'affichent. |
| 63 | Perçage : un clic sur la seconde embase (autre face, même plan) remplace la position au lieu de l'ajouter ; il faut une symétrie. | **Corrigé** (#302) : les faces au même plan reçoivent les trous d'un même perçage ; chaque centre aimanté reste lié à son embase (selftest p174). |
| — | Les relations se posent sur une sélection faite avant (Ctrl+clic pour ajouter), et les axes de l'origine ne se cliquent pas : une ligne d'axe sert de symétrie. | Voulu : comme dans les modeleurs courants. |

## 13. Assemblage : palier, arbre, bride, vis

Premier parcours d'assemblage. Pièces préparées par script (palier à
semelle, arbre Ø25 à épaulement, bride Ø70 à quatre trous, vis), puis
tout à la souris : insertion, arbre concentrique au palier et plaqué
contre lui, bride concentrique à l'arbre (Alt+glisser) à 17 mm du
palier, vis dans la bride, répétition, interférences, vue éclatée,
enregistrement, bride passée de 12 à 16 mm, réouverture.

| # | Accroc | Suite |
|---|--------|-------|
| 64 | Assemblage enregistré puis rouvert : l'arbre est là, la vue est vide. Les liens partaient du dossier temporaire de la première insertion. | **Corrigé** : les liens sont refaits depuis le dossier choisi ; ceux d'un fichier plus ancien sont retrouvés à l'ouverture, une pièce introuvable est nommée (selftest p175, p176). |
| 65 | Pièce libre cliquée avant la pièce fixée : la pièce fixée se déplace, et un ensemble déjà contraint se défait sous « Assemblage à jour ». | **Corrigé** : la pièce qui tient au bâti ne bouge pas, quel que soit l'ordre des clics ; une contrainte qui déplacerait une pièce fixée est refusée (selftest p177). |
| 66 | Ctrl+S sur un assemblage neuf l'écrit sans rien demander dans le dossier temporaire, où le suivant l'écrase. | **Corrigé** : le premier enregistrement demande où l'écrire (selftest p175). |
| 67 | Une contrainte posée ne se modifie pas (renommer, commenter, supprimer seulement). | **Corrigé** : double-clic ou « Modifier » rouvre le panneau (selftest p178). |
| 68 | Distance : le côté dépend de l'ordre des clics ; une valeur négative ferme le panneau et perd les faces choisies. | À discuter. |
| 69 | Supprimer un composant laisse ses contraintes dans l'arbre. | À discuter. |
| 70 | Répéter : en ligne seulement, pas autour d'un axe ; les copies n'ont pas de contrainte. | À discuter. |
| 71 | Choisir une face pour une contrainte allume tout le composant ; les flèches de déplacement couvrent des faces ; les faces se comptent depuis 0. | À discuter. |
| 72 | Glisser un composant contraint : il quitte son axe à l'écran, le solveur ne l'y ramène qu'au lâcher. | À discuter. |
| 73 | Pas d'« Ouvrir la pièce » depuis un composant. | **Corrigé** : clic droit sur le composant, dans l'arbre ou dans la vue. L'assemblage attend de côté, modifications et annulations comprises ; « Revenir à l'assemblage » reprend la nouvelle forme et résout les contraintes (selftest p225, p226). |

## 14. Support moteur : les commandes de modélisation récentes

Pièce faite à la souris avec les commandes ajoutées après la 0.11.1 :
lamage M6 passé en M8, trou taraudé M5 borgne, perçage inséré avant un
congé, réseau 3 × 2 à deux occurrences sautées, plan tangent et départ
décalé, extrusions « jusqu'au suivant » et « jusqu'au corps », balayage à
coins, corps copié, fractionné, mis à l'échelle, pièce insérée. Puis cotes
changées en amont, enregistrement, réouverture, et contrainte
concentrique retournée dans un assemblage.

| # | Accroc | Suite |
|---|--------|-------|
| 74 | Clic droit en bas d'un long arbre : le menu dépasse de l'écran, « Supprimer » ne s'atteint pas. | **Corrigé** : le menu remonte, et défile s'il est plus haut que l'écran. |
| 75 | Tab, une commande ouverte, cache la pièce et perd la sélection. | **Corrigé** : Tab va à la première valeur du panneau. |
| 76 | Répétition rééditée : l'aperçu se dessine sur la pièce finale, pas sur celle de son rang. | **Corrigé** : lire le repère d'une flèche ne rend plus la barre (selftest p215). |
| 77 | Extrusion « jusqu'au corps » : environ 9 s sur une pièce à trous. | **Corrigé** : environ 2 s, les faces hors du trajet sont écartées d'abord. |
| 78 | Barre de retour et réédition refusées (« Null shape ») quand une fonction plus bas dépend d'un autre corps. | **Corrigé** : ce qui attend sous la barre ne compte pas comme une erreur (selftest p215). |
| 79 | Les corps copiés portent le même nom coupé, « Déplacer/Copier des co… ». | **Corrigé** : « Déplacer/Copier1 », « Déplacer/Copier2 ». |
| 80 | Pièce à plusieurs corps insérée dans un assemblage : seul le premier vient, même fondu dans un autre ; la pièce est incomplète. | **Corrigé** : le composant emporte tous les corps de la pièce, et les suit quand elle change (selftest p216, p240, p241). |
| 81 | Verrouillage majuscule : Ctrl+Z et Ctrl+Y ne font rien. | **Corrigé**. |
| 82 | L'export ne sort que le corps actif. | **Corrigé** : tous les corps visibles partent ; un corps masqué reste de côté, et le message le dit (selftest p246). |
| 83 | Congé ouvert pendant qu'on glisse la barre : le panneau reste sur l'ancienne pièce. | **Corrigé** : la barre attend que la commande soit validée ou annulée, et le dit ; la saisie reste. |
| 84 | Déplacer réédité : la zone « Corps » montre le nom d'aujourd'hui, pas celui à ce rang. | **Corrigé** : le même nom que dans le dossier des corps, pour une répétition de corps aussi. |
| 85 | Assemblage neuf enregistré dans un autre dossier que ses pièces : « Pièces introuvables » à la réouverture. | **Corrigé** : les liens partent du dossier de l'assemblage dès le premier enregistrement (selftest p239). |

La courbe guide, la rotation de corps, la contrainte passée en distance,
les plans par trois points, par une arête, normal et à mi-distance, la
répétition circulaire et l'arrêt au sommet : section 15. Non essayé :
Windows.

## 15. Ce que le support moteur n'avait pas couvert

Petites pièces dont l'esquisse est posée par script, chaque commande
ensuite à la souris : création, réédition, puis cote changée en amont. Les
quatre définitions de plan, l'arrêt sur un sommet, la répétition
circulaire (axe d'origine et arête, occurrence sautée, angle partiel), la
courbe guide du balayage, la rotation de corps (axe, arête, copies), la
contrainte coïncidente passée en distance, le congé à plusieurs rayons, le
taraudage à pas fin, la pièce insérée dont le fichier change, les
extrémités du lissage, « Ouvrir la pièce » : les formes et les volumes
relevés sont justes, les plans et l'arrêt suivent les cotes.

| # | Accroc | Suite |
|---|--------|-------|
| 85 | OK avec une valeur invalide ferme le panneau : tout ce qui était saisi est perdu, et à la réédition la barre d'état finit sur « À jour. » | **Corrigé** : le panneau reste ouvert et dit ce qui manque. |
| 86 | Réédition refusée par le moteur (rayon trop grand, courbe guide née après) : le panneau se ferme, la saisie est perdue. À la création il se rouvrait déjà. | **Corrigé** : il se rouvre avec la saisie, à la réédition et pour les contraintes d'assemblage. |
| 87 | Distance négative dans une contrainte : le message accuse les faces choisies. | **Corrigé** : il nomme la distance ; le panneau reste ouvert (moitié de l'accroc 68). |
| 88 | Contrainte de distance : le champ s'appelle « Distance / rayon 1 / pas ». | **Corrigé** : un nom par type de contrainte. |
| 89 | Perçage ou esquisse sur une face courbe : message anglais du modeleur (« No planar face in AttachEngine3D… »). | **Corrigé** : « choisissez une face plane » (selftest p240). |
| 90 | Répétition circulaire : « Angle total » à la création, « Angle » à la réédition. | **Corrigé**. |
| 91 | Rotation autour d'une arête : seules celles du corps actif se cliquent, un clic sur un autre corps ne fait rien et ne le dit pas. | **Corrigé** : l'arête d'un autre corps se survole et se clique, sans changer de corps actif ; la zone la montre sous le nom de son corps, à la réédition aussi (selftest p241). |
| 92 | Plan de référence posé sur une face : la liste « Plan » affiche toujours « Plan de dessus », qui ne sert plus. | **Corrigé** : tant qu'une face est choisie, la liste n'affiche aucun plan ; y choisir un plan vide la zone. |
| 93 | Répéter un corps selon une arête : seules celles du corps actif se cliquent, et rééditée depuis un autre corps, la répétition montre l'arête de même numéro du mauvais corps. | **Corrigé** : l'arête d'un autre corps se prend, et garde son corps (selftest p247). |
| 94 | Réseau circulaire de corps : le panneau propose une arête circulaire, le moteur la refuse. | **Corrigé** : son axe est pris (selftest p247). |
| 95 | Congé sur le bord rond d'un lissage carré vers rond : deux des cinq arcs, choisis seuls, sont refusés. | **Corrigé** : quand un arc seul échoue, tout le cercle s'arrondit (selftest p245). Un chanfrein trop grand sur ce bord reste refusé par le modeleur. |
| 96 | Congé sur une arête où deux faces se prolongent sans angle : message anglais du modeleur. | **Corrigé** : « rien à arrondir ici » (selftest p245). |
| 97 | Fonction d'origine d'une répétition supprimée : les copies restent, figées, sans message. | **Corrigé** : refusé tant que la répétition n'a qu'elle ; sinon elle continue avec les autres (selftest p248). |

Non essayé : Windows.

## 16. Les fonctions de modélisation suivantes, combinées

Petites pièces dont l'esquisse est posée par script, chaque commande
ensuite à la souris, volumes contrôlés : congé à rayon variable, symétrie
d'un corps, révolution jusqu'à une face et à paroi mince, balayage rond et
torsion, coque à plusieurs épaisseurs, répétition d'une répétition,
répétition le long d'une courbe. Création, réédition, cote changée en
amont, puis mélanges : répéter une rainure en hélice, symétriser une
répétition sur courbe ou une pièce coquée, percer une coque, ajouter une
anse à un vase coqué.

| # | Accroc | Suite |
|---|--------|-------|
| 98 | Ressort rond : plus d'une minute avant de voir la pièce ou son aperçu. | **Corrigé** : environ 2 s (selftest p351). |
| 99 | Révolution « jusqu'à la face » quand le profil est déjà dans le plan de cette face : elle tourne d'environ 267°, sans message. | **Corrigé** : refusée ; le message dit de donner un angle (selftest p350). |
| 100 | Balayage plus gros que son pas, ou copies torsadées confondues : de la matière manque, sans message. | **Corrigé** : refusé (pytest, test_lostmatter). |
| 101 | Rainure torsadée répétée : copies perdues ou volume faux. | **Corrigé** (selftest p352). La répétition reste lente, 10 à 30 s. |
| 102 | Extrusion « jusqu'à la face » : le décalage va avant ou après la face selon la place du profil. | **Corrigé** : avant la face, après avec « Inverser le décalage » (selftest p353). |
| 103 | Corps symétrisés tous nommés « Symétrie de corps », puis « …001 ». | **Corrigé** : numérotés (selftest p354). |

Non essayé : Windows.

## 17. Axes, extrusion orientée, remplissage, combiner, faces

Petites pièces dont l'esquisse est posée par script, chaque commande
ensuite à la souris, volumes contrôlés : axes et points de référence
(face ronde, deux points, deux plans, normale), réseau circulaire et
révolution autour d'eux, extrusion le long d'un axe, enlèvement qui garde
l'intérieur, remplissage, occurrences à sauter (remplissage, esquisse,
courbe), combiner trois corps, déplacer et remplacer une face. Création,
réédition, cote changée en amont ; une pièce enregistrée et rouverte
(révolution autour d'un axe, faces déplacées).

| # | Accroc | Suite |
|---|--------|-------|
| 104 | Face remplacée par une surface plus haute : la surface redescendue sous la face, ou la pièce qui la dépasse, la face ne suit plus, sans message. | **Corrigé** : la matière s'ajoute ou s'ôte selon le côté (selftest p395). |
| 105 | Supprimer l'extrusion d'un corps outil de Combiner : refusé par « Tool shape is null », et la ligne change de place dans l'arbre. | **Corrigé** : Combiner continue avec ses autres corps ; s'il n'en a pas d'autre, le refus le dit (selftest p361). |
| 106 | Commande qui attend une face : un clic près d'un bord vise l'arête et ne fait rien. | **Corrigé** : ces commandes traversent les arêtes. |
| 107 | Remplissage à occurrences sautées, trame changée : les sauts tombent sur d'autres copies, ou restent dans la liste sans effet. | **Corrigé** : changer de trame vide la liste. |
| 108 | Deux « Déplacer la face » : la seconde s'appelle « Déplacer la face001 ». De même pour remplacer, supprimer une face, les répétitions par esquisse, table, courbe, remplissage, et Combiner. | **Corrigé** : numérotés comme les autres. |

Une intersection sans matière commune vide la pièce sans message : la
ligne reste rééditable. Une pièce importée n'a été essayée que par script
(faces déplacées, remplacée, remplie) : volumes justes. Non essayé :
Windows.

## 18. Restes des essais précédents

| # | Accroc | Suite |
|---|--------|-------|
| 109 | Ressort dont le diamètre atteint le pas : accepté, alors que ses spires se touchent ; la pièce est abîmée sans message. | **Corrigé** : refusé, à la création, à la réédition et quand le pas de l'hélice change (selftest p356). Seulement pour un profil rond qui ajoute de la matière : un filet dont les flancs se touchent reste permis. |
| 110 | Congé ou chanfrein répété seul : copie invisible, ou entaille au milieu d'une arête. | **Corrigé** : refusé quand une copie ne trouve pas la même arête ; le message dit de choisir aussi la fonction habillée. D'un coin au coin semblable, il se répète (selftest p357). |
| 111 | Assemblage : toutes les pièces sont remaillées à chaque affichage. | **Corrigé** : une pièce se maille une fois pour toutes ses instances, un déplacement ne refait rien (selftest p358). |

Restent : la répétition d'une torsion est lente (4 rainures sur 180° : 8 à
12 s ; 8 rainures : 48 s), le temps passe dans le booléen du modeleur. La
direction d'une répétition de fonctions se prend désormais aussi sur l'arête
d'un autre corps (selftest p252), sauf la direction 2 et le remplissage.

## 19. Équations, enroulement, congé plein, corps, coque fermée

Petites pièces dont l'esquisse est posée par script, chaque commande
ensuite à la souris, volumes contrôlés : enroulement d'une esquisse et
d'un texte (fût, alésage, arrondi d'un coin, sommet d'un congé plein),
congé plein, coque fermée à plusieurs épaisseurs, extrusion et enlèvement
depuis un sommet, corps coupés par une face plane ou ronde, corps répétés
par table, esquisse, courbe et remplissage, corps enregistrés et leur
assemblage, répétition selon l'arête d'un autre corps, ressort au pas,
habillage répété seul. Création, réédition, équations, configurations,
cote changée en amont, annulation ; puis mélanges : boîtier fermé coupé
en deux par un plan, gravure sur un congé plein, fichier rouvert.

| # | Accroc | Suite |
|---|--------|-------|
| 112 | Tableau des configurations, après une fonction ajoutée : les autres configurations montrent 0 pour ses cotes, et OK est refusé (« cote inconnue »). | **Corrigé** : elles montrent la valeur qu'elles prendraient, et se modifient (selftest p456). |
| 113 | Variable nommée H, T, e, mm… : acceptée, mais aucune équation ne la lit, car c'est une unité. | **Corrigé** : le nom est refusé à la création, pour une cote d'esquisse aussi (selftest p457). |
| 114 | Équation fausse : message en anglais du modeleur (« Property 'L' not found in 'Pad' »). | **Corrigé** : le message dit quoi écrire ; « =Variables.L » est accepté (selftest p457). |
| 115 | « Déplacer la face » a une « Épaisseur » dans le tableau des configurations, un texte une « Distance ». | **Corrigé** : Distance, Hauteur. |
| 116 | Supprimer une fonction dont la suite dépend : « supprimé, mais l'aval casse », alors que rien n'est supprimé. | **Corrigé** : le message dit qu'elle reste, et pourquoi. |
| 117 | La touche Suppr ne fait rien sur la fonction choisie. | **Corrigé** : elle la supprime, après la même question que le menu. |
| 118 | Balayage le long d'une hélice : une ligne « Trajectoire — Hélice » sans icône, qui ne s'ouvre pas. | **Corrigé** : cachée (selftest p457). |
| 119 | Réseau linéaire à distance négative : « Pattern length too small ». | **Corrigé** : le message renvoie à « Inverser la direction ». |
| 120 | Enregistrer les corps : un fichier de sauvegarde de l'assemblage dès la première écriture. | **Corrigé** (selftest p484). |

Non essayé : Windows.

## 20. Contraintes et répétitions d'assemblage

Un socle percé, un arbre, un plot : contraintes posées dans les deux ordres
de clic, retournées, modifiées ; composant supprimé ; plot répété autour du
perçage puis le long d'une arête, original déplacé, copie supprimée.

| # | Accroc | Suite |
|---|--------|-------|
| 121 | Coïncidente, distance ou parallèle entre deux faces à 90° exactement (pièce juste insérée) : la pièce reste de travers, « Assemblage à jour ». | **Corrigé** : la pièce est orientée avant de résoudre, la contrainte vérifiée après ; impossible, elle est refusée et rien ne bouge (selftest p510). |
| 122 | « Opposé » refusé selon l'ordre des clics quand la pièce est déjà centrée. | **Corrigé** : la pièce fixée ou la plus ancienne sert toujours de référence (selftest p510). |
| 123 | Distance : pas moyen de choisir l'autre côté de la face. | **Corrigé** : case « Autre côté ». |
| 124 | Supprimer un composant laisse ses contraintes. | **Corrigé** : elles partent avec lui, sa fixation aussi (selftest p511). |
| 125 | Panneau Contrainte : toute la pièce s'allume, les flèches de déplacement couvrent les faces, les faces se comptent depuis 0. | **Corrigé**. |
| 126 | Répéter un composant : pas X, Y, Z seulement, copies indépendantes. | **Corrigé** : le long d'une arête ou d'une face, ou autour d'un axe ; les copies suivent l'original, une pièce se contraint à une copie, la répétition se modifie (selftest p512). |

| 127 | Glisser une pièce ignore ses contraintes jusqu'au lâcher. | **Corrigé** : la fenêtre calcule où vont la pièce et celles qui lui sont liées, mécanismes fermés compris ; au lâcher, le moteur contrôle et enregistre, en une annulation (selftest p513). |
| 128 | Limites d'angle et de longueur sans effet : un pivot limité à 30° tourne à 80°. | **Corrigé** : la pièce s'arrête à la butée, au glisser comme au panneau Déplacer ; posée hors butée, elle y entre (selftest p513). |
| 129 | Répéter : aucun aperçu avant de valider, et un seul composant à la fois. | **Corrigé** : les copies se montrent en fantôme à chaque saisie, celles d'avant s'effacent à la réédition ; les pièces se choisissent dans la vue ou l'arbre, à la création comme ensuite (selftest p514). |
| 130 | Engrenages, crémaillère, vis, courroie : tourner une pièce n'entraîne jamais l'autre, même après le lâcher (le solveur natif mesure ces liaisons depuis la position de départ de chaque résolution). | **Corrigé** : la fenêtre entraîne l'autre pièce, au glisser comme au panneau Déplacer ; les roues au contact tournent en sens contraires quel que soit le sens des faces choisies (selftest p515). |

Restent : les distances autres qu'entre plans et cylindres ne suivent qu'au
lâcher. Un couplage ne compte que si ses deux pièces sont guidées (pivot,
glissière…) ; une roue à denture intérieure se pose comme une courroie. L'aperçu d'une
répétition ne montre pas les pièces contraintes à ses copies, qui suivent
à la validation.

## 21. Travail non enregistré

Moteur arrêté de force (`kill -9`) sur une pièce neuve, une pièce modifiée
en pleine esquisse, un assemblage neuf, puis modifié, et une pièce ouverte
depuis son assemblage, les deux modifiés.

| # | Accroc | Suite |
|---|--------|-------|
| 131 | FreeSolid s'arrête brusquement : tout ce qui n'était pas enregistré est perdu. | **Corrigé** : une copie de secours se fait toute seule, au plus toutes les 30 secondes, dans `FreeSolid/Copies de secours` du dossier personnel ; au démarrage suivant, l'accueil propose les documents récupérés (`engine/recovery.py`, selftest p520). Le fichier de l'utilisateur n'est jamais touché. |
| 132 | Fermer la fenêtre de l'application perd le travail sans rien demander. | **Corrigé** : Enregistrer, Fermer sans enregistrer ou Annuler (`app/closing.js`) ; la mise à jour demande aussi avant de relancer. |
| 133 | Moteur arrêté : « Failed to fetch ». | **Corrigé** : le message dit de relancer, et que la copie sera proposée. |

Restent : les dernières secondes avant un plantage peuvent manquer ; l'historique
d'annulation ne revient pas. L'application ne relance pas seule un moteur
arrêté. Sur Mac, Cmd+Q quitte sans question : la copie de secours est alors
proposée au retour.

## 22. Extensions et calcul long

Essai à la souris, dans un navigateur, avec une extension de démonstration
qui fabrique un STEP en six secondes : installer le `.zip`, redémarrer le
moteur, lancer le calcul, créer une pièce pendant qu'il tourne, ouvrir le
résultat, arrêter un second calcul, supprimer l'extension.

- Le dialogue de fichiers ne montrait pas les `.zip` : le moteur filtre la
  liste (`_LIST_EXTENSIONS`). Corrigé.
- Un script qui importe FreeCAD après `json` perd `json` : le chargement de
  FreeCAD efface des noms du script. Écrit dans `plugins/README.md`.
- Pas essayé : l'application de bureau (bouton « Redémarrer », question à la
  fermeture) et Windows.

## 23. Boîtier, flacon, vanne, poulie, arbre fileté

Relevé sur la 0.18.0, commandes surtout à la souris, esquisses par script :
un boîtier en dépouille et son couvercle, un flacon à col fileté, un corps
de vanne à brides, une poulie clavetée, un arbre M12.

| # | Accroc | Suite |
|---|--------|-------|
| 134 | « Projeter les arêtes » laisse de côté les coins arrondis d'un boîtier en dépouille (des ellipses) : contour ouvert, pas de lèvre possible. | **Corrigé** : ellipses et courbes libres se projettent et se décalent (selftest p580). |
| 135 | Enlèvement parti du mauvais côté : rien n'est enlevé, « À jour. » | **Corrigé** : refusé à la création, le message dit d'inverser la direction (selftest p582). |
| 136 | Paroi mince avec une partie seulement des contours : « cette fonction n'a pas d'esquisse pour profil ». | **Corrigé**, à la réédition aussi (selftest p581). |
| 137 | Perçage sur une face inclinée : pas de champs de position. | **Corrigé** : deux coordonnées, la troisième suit la pente (selftest p583). |
| 138 | Paroi mince sur deux contours l'un dans l'autre, pris ensemble : pièce pleine vers l'intérieur, bande des deux côtés vers l'extérieur, sans message. | **Corrigé** : refusé, le message dit de n'en choisir qu'un (selftest p584). |

Restent : le décalé d'un contour à ellipses est bloqué, sans cote qui le
pilote. Une cote changée après coup qui met un enlèvement à vide n'est pas
signalée, ni une esquisse changée après coup qui emboîte les contours d'une
paroi mince. « Décaler » refuse les arêtes restées liées à la pièce. Manquent :
filetage extérieur, perçage sur une face ronde, lèvre et gorge. Non essayé :
Windows.
