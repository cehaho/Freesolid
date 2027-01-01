# plugins/ — les modules verticaux

FreeSolid est un outil de CAO généraliste. Ce qui relève d'un métier
particulier vit dans un **plugin** : un répertoire posé ici, chargé au
démarrage du moteur.

## Installer un plugin

Depuis l'application : Paramètres > Extensions > « Installer une
extension… », puis son `.zip`. Le même écran la désactive et la supprime.
Elle est rangée dans `~/FreeSolid/Extensions`, qu'une mise à jour de
FreeSolid ne touche pas.

À la main, pour développer : déposez son répertoire ici, et redémarrez le
moteur :

```
plugins/
└── exemple/
    ├── plugin.json     manifeste : nom, module, opérations, dossier statique
    ├── plugin.py       enregistre crochets, opérations et contributions
    └── ui/             le JavaScript, servi sous /plugins/<nom>/…
```

Il n'y a **pas de chargement à chaud** : la liste est lue une fois, au
démarrage. Personne n'a besoin de brancher un plugin sans redémarrer un
logiciel de CAO, et le rechargement à chaud multiplierait les états
possibles. L'écran « Extensions » note ce qu'on lui demande et l'applique
au démarrage suivant.

## Préparer le `.zip`

- `plugin.json` est à la racine de l'archive ou dans un dossier. S'il y en a
  plusieurs, le moins profond compte : le `.zip` que GitHub fabrique d'un
  dépôt convient.
- Le dossier installé prend le nom du paquet de `module` :
  `"module": "exemple.plugin"` donne `exemple/plugin.py`, à côté de
  `plugin.json`. Ce nom ne peut pas être celui d'un module Python existant.
- Limites : 2 Go décompressés, 50 000 fichiers ; ni lien symbolique, ni
  mot de passe.
- N'écrivez rien dans ce dossier : une mise à jour le remplace en entier.
- FreeSolid n'installe aucune bibliothèque Python. Le plugin a celles de
  FreeCAD ; les autres doivent être dans l'archive ou installées par lui.

Une extension mise à jour s'installe par-dessus l'ancienne, avec son
nouveau `.zip`.

## Ce qu'un plugin peut faire

Le registre (`engine/plugins.py`) offre, côté moteur, cinq points de
contribution — `after_recompute`, `tree_contribution`, `mesh_contribution`,
`op`, `selftest_step` — et cinq crochets de reconnaissance :
`tolerates_invalid`, `boolean_tool`, `deletes_feature`, `internal_object`
(un objet du plugin, hors de l'arbre) et `tree_node` (un nœud que le plugin
montre dans sa section de l'arbre). Le noyau ne lit aucune propriété propre
à un plugin : il lui pose la question.

Les paramètres d'une opération se déclarent dans `plugin.json` avec les
types `int`, `float`, `str`, `nom` (texte non vide), `list`, `dict` ou
`bool`.

Côté client (`app/plugins.js`) : `ribbon`, `feature`, `hud`, `key`,
`treeRow`, `viewport`, `pointer`, et trois points pour s'appuyer sur le
noyau sans le dupliquer :

- `featureButton(id, coreButton)` — un bouton de l'onglet du plugin ouvre
  une fonction du noyau (par exemple Combiner, `btn-boolean`) ;
- `combineTools({ options, confirm, finished })` — des corps outils de plus
  pour Combiner, une confirmation avant une combinaison longue, et sa durée
  une fois finie, dite pour chaque corps outil (`app/combine.js`) ;
- `progress(handler)` — chaque sondage d'avancement d'une opération longue.

La surface privée du noyau qu'un plugin a le droit d'appeler est
**épinglée par un test** — `tests/test_plugins.py::test_surface_plugin_reste_disponible`.
La renommer casserait un plugin hors dépôt sans que rien ne s'allume ici.

## Choisir un fichier

```js
const scan = await api.pickFile({
  title: "Choisir un scan",
  filters: [{ label: "Maillage", extensions: [".stl", ".obj", ".ply"] }],
});
if (scan) await api.call("exemple_convertir", { entree: scan });
```

C'est la fenêtre du système dans l'application de bureau, celle de
FreeSolid dans un navigateur. Elle rend le chemin complet, ou `null` si l'on
renonce. Avec `save: true` et `defaultName: "piece.step"`, elle demande où
écrire, et confirme avant de remplacer un fichier.

La fenêtre de FreeSolid ne montre que les types de `_LIST_EXTENSIONS`
(`engine/protocol.py`) : `.fcstd`, `.step`, `.stp`, `.iges`, `.igs`, `.stl`,
`.obj`, `.ply`, `.3mf`, `.dxf`, `.sldprt`, `.x_t`, `.x_b`, `.zip`.

`title`, `accept` (le bouton) et les libellés s'affichent tels que le plugin
les donne.

## Un calcul long

Le moteur ne fait qu'une opération à la fois : un calcul de plusieurs
minutes dans une opération bloquerait tout. Il se lance dans un processus à
part, et l'opération rend tout de suite :

```python
import os

def register(registre):
    def convertir(kernel, entree, sortie):
        script = os.path.join(os.path.dirname(__file__), "travail.py")
        return {"job": registre.start_job(
            "Conversion du scan",
            [registre.python(), script, entree, sortie])}
    registre.op("exemple_convertir", convertir)
```

`start_job(libelle, commande, dossier=None, env=None)` accepte n'importe
quel programme. `registre.python()` est le Python livré avec FreeCAD ; le
script y trouve `import FreeCAD`. **Importez FreeCAD en premier** : son
chargement efface des noms du script, dont `json` et `time`.

Le programme écrit sur sa sortie standard, une ligne JSON à la fois :

```python
import FreeCAD, Part
import json, sys

def dire(**message):
    print(json.dumps(message), flush=True)

dire(phase="Surfaces", fait=3, total=12)   # fait et total facultatifs
dire(resultat=sys.argv[2])                 # fichier à ouvrir, à la fin
dire(erreur="le maillage est ouvert")      # en cas d'échec
```

- Toute autre ligne est du journal. Si le programme échoue (code de sortie
  non nul) sans `erreur`, les quinze dernières lignes sont montrées.
- FreeSolid affiche la carte du calcul : phase, compte, durée, « Arrêter »,
  puis « Ouvrir le résultat ». Le plugin n'a rien à dessiner. Le résultat
  peut être tout ce que « Ouvrir » accepte (`.step`, `.FCStd`…).
- Arrêter tue le programme et ceux qu'il a lancés, sans prévenir : écrivez
  le résultat sous un nom provisoire, puis renommez-le.
- Fermer FreeSolid arrête les calculs, après une question.
- Le programme n'a pas accès au document ouvert : donnez-lui des fichiers.

Côté client, `api.jobs(handler)` reçoit la liste des calculs à chaque
regard (`id`, `plugin`, `state` : `running`, `done`, `failed` ou `stopped`,
`phase`, `done`, `total`, `seconds`, `result`, `error`).

## Un plugin absent est un silence, pas une erreur

Le registre attrape toute exception autour du `register()` d'un plugin :
un plugin cassé ne doit pas empêcher FreeSolid de démarrer. L'erreur part
dans `registry.notes`.

Ça a un revers. Le selftest ne rend alors que les indicateurs du noyau —
tous verts — et `run-selftest.py` sort 0. **Un plugin qui ne se charge
plus rend une CI verte.** C'est exactement ce qu'une CI de plugin croit
vérifier et ne vérifiait pas.

Deux remèdes, tous deux dans `scripts/run-selftest.py` :

- les notes du registre sont **imprimées à chaque lancement** — une panne
  de chargement est lisible au lieu d'être muette ;
- `FREESOLID_SELFTEST_PLUGINS=nom1,nom2` **exige** ces plugins : chargés,
  et ayant contribué au moins un indicateur. Sinon, sortie 1.

C'est au dépôt du plugin de poser la variable dans sa CI — lui seul sait
ce qui doit être là. Le noyau, lui, ne doit rien exiger : il tourne très
bien sans aucun plugin.

## Sécurité

Un plugin est du Python arbitraire, dans le processus du moteur, avec les
mêmes droits. **Pas de bac à sable.** L'écran « Extensions » le rappelle
avant d'installer ; un plugin posé à la main ne demande rien, contrairement
au nœud Python de `engine/scriptnode.py`.

La différence est délibérée : un script arrive dans un `.FCStd` qu'on a pu
recevoir de n'importe qui, un plugin est un répertoire que vous avez
**délibérément posé** ici. Le geste d'installation *est* le consentement,
comme pour n'importe quel paquet.

Le manifeste, lui, reste validé et jailé : ni `..`, ni chemin absolu, ni
séparateur dans `module` ou `statique`.

## Où vivent les plugins

Chaque plugin a son propre dépôt, et sa CI clone FreeSolid pour lancer la
suite combinée. Ce répertoire ne versionne que ce README : un plugin posé
ici est ignoré par git (`.gitignore`).
