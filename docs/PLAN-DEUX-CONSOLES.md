# Deux consoles, une famille : plan de migration

État : **proposition du 25 décembre 2026, à valider. Rien n'est construit.**

## Le but

Aujourd'hui, le Kubb est un écran prêté à la console portable : il lui
demande tout. Demain, le Kubb et le Redmi sont **deux consoles maOS à part
entière**, avec la même interface et le même fonctionnement. Elles se
retrouvent sur le serveur de la famille.

| | Aujourd'hui | Demain |
|---|---|---|
| Profils, sauvegardes | sur la portable | sur chaque console, accordés par le serveur |
| Jeux de la télé | téléchargés par la portable, puis recopiés | téléchargés par le Kubb |
| Allumer la télé | « Diffuser » depuis la portable | on allume le Kubb |
| La portable sur la télé | indispensable | une manette comme les autres, si on veut |
| Mises à jour du Kubb | apportées par la portable | par lui-même |

## Les règles

1. **Chaque console marche seule.** Sans Internet ni serveur, on joue à tout
   ce qui est déjà dessus. Le serveur accorde, il n'autorise pas.
2. **Une sauvegarde n'est jamais écrasée en silence.** En cas de doute, on
   garde les deux et on demande.
3. **Une seule interface.** Chaque console montre ce qu'elle sait faire. Rien
   n'est écrit pour un appareil précis.
4. **L'ancien chemin reste jusqu'à ce que le nouveau soit éprouvé.** Chaque
   étape laisse une maOS qui marche, et peut être annulée.
5. **On copie avant de migrer, et la migration n'efface rien.**

## Ce qu'on a déjà

- **Sur le Kubb :** l'interface, les émulateurs rétro, Dolphin, les manettes
  Bluetooth, les places des joueurs, le démarrage rapide.
- **Sur le serveur :** la bibliothèque, les liens par QR code, plusieurs
  consoles, et surtout les **membres de la famille**, déjà les mêmes sur toutes
  les consoles. Un profil peut déjà être relié à un membre.
- **Sur le Redmi :** le mode manette Bluetooth d'Android est présent et
  activé. Il reste à l'essayer.

## Ce qui manque

- **Kubb :** 42 fonctions de l'interface sont aujourd'hui demandées à la
  portable (profils, stockage, jeux, apps, Wi-Fi, serveur, codes, mises à
  jour…). Le Kubb doit y répondre lui-même. Certaines n'ont pas de sens chez
  lui (limite de charge, root) et y seront masquées.
- **Serveur :** les sauvegardes sont rangées **par console**, avec une seule
  version précédente. Il les faut **par membre**, avec un historique.
- **Redmi :** envoyer ses sauvegardes ne suffit plus, il doit aussi recevoir
  les plus récentes. Et il lui faut l'app « Manette ».

---

# Les étapes

## Étape 0 : un socle sûr

*Ces défauts de l'audit comptent quelle que soit la suite.*

- « Pas de réponse » n'est plus jamais pris pour « console neuve » : les
  profils ne peuvent plus être remplacés par « Joueur 1 ».
- Une console réinitialisée récupère les profils du serveur avant d'envoyer
  les siens.
- Supprimer un profil : double confirmation, récupérable 30 jours.
- Stockage plein : vérifié avant l'installation, et message clair si une
  sauvegarde échoue.
- Sauvegardes et fichiers du serveur protégés d'une coupure de courant.
- Copie de secours du serveur chaque nuit, ailleurs.
- Publication seulement une fois les tests réussis. Aucune installation
  pendant une partie, sur la télé non plus.
- La page de maOS qui plante est relancée, sans faire tomber l'app.

**Fini quand :** chaque défaut a un test qui échouait avant, et une
restauration de la copie de secours a été essayée pour de vrai.

## Étape 1 : quatre essais courts

*Leurs réponses peuvent changer le plan. Aucun ne modifie maOS.*

| Essai | Si ça échoue |
|---|---|
| Le Redmi en manette Bluetooth sur le Kubb : boutons, sticks, délai, écran éteint | Mode manette par le Wi-Fi, comme aujourd'hui |
| Deux manettes pendant une demi-heure, avec le Kubb sur le Wi-Fi de la maison ; la DualShock revient avec le bouton PS | Câble réseau, Wi-Fi 5 GHz, ou clé Bluetooth séparée |
| La veille du Kubb : réveil par son bouton, puis par une manette | Arrêt complet, démarrage au bouton |
| Reprendre une même sauvegarde entre les deux machines, pour chaque système | Ce système garde ses sauvegardes séparées |

## Étape 2 : le serveur de la famille

- Une sauvegarde appartient à **un membre et un jeu** (avec son système : deux
  jeux de même nom ne se mélangent plus).
- **Historique :** les 10 dernières versions, plus une par jour pendant
  30 jours. « Remettre cette version » dans maOS Admin.
- Chaque envoi dit **de quelle version il part**. Si une autre console a avancé
  entre-temps, le serveur garde les deux et le signale.
- Les sauvegardes instantanées restent propres à chaque console : elles
  dépendent de l'émulateur.
- Les réglages de chaque console (volume, luminosité, Wi-Fi) restent chez elle.
- Les profils sans membre restent locaux, comme aujourd'hui.
- Les consoles actuelles continuent de fonctionner avec l'ancienne méthode.

**Fini quand :** deux consoles simulées s'échangent des sauvegardes, avec
coupures, conflits et retours en arrière, sans rien perdre.
**Retour arrière :** l'ancien rangement n'est pas touché.

## Étape 3 : le Redmi passe au nouveau rangement

1. Copie complète, du Redmi et du serveur.
2. **Essai à blanc** : une liste « ce profil devient ce membre, avec ces
   sauvegardes », que tu relis. Rien n'est modifié.
3. Après ton accord, la migration. Les anciens fichiers restent en place.
4. Ensuite, au lancement d'un jeu, le Redmi prend la dernière version. Hors
   ligne, il joue avec la sienne et l'envoie plus tard.

**En cas de conflit**, un seul écran : les deux parties, leur console et leur
heure. On choisit, et l'autre reste dans l'historique.

**Fini quand :** toutes les sauvegardes d'avant sont retrouvées, comparées une à
une avec la copie.

## Étape 4 : le Kubb devient autonome

*Écrite et testée (2026-12-25) : Dock 0.6.0, interface 0.9.109, serveur 31.
Reste : les programmes qui lancent l'affichage ne se mettent pas à jour seuls.*

*Le plus gros morceau, en quatre temps. Le mode actuel reste disponible.*

1. **Son stockage et ses profils :** réglages, jeux, apps et sauvegardes sur
   son disque.
2. **Son lien avec le serveur :** QR code affiché sur la télé, bibliothèque,
   téléchargements, sauvegardes, membres, codes.
3. **Ses mises à jour :** il les prend seul. La nouvelle version est essayée, et
   l'ancienne revient si elle ne démarre pas, y compris pour les programmes
   qui lancent l'affichage.
4. **Ses réglages :** Wi-Fi, manettes, son, code admin.

Un jeu que la console ne peut pas lancer reste visible dans la bibliothèque,
mais ne s'y télécharge plus.

**Fini quand :** Redmi éteint, on installe un jeu depuis la télé, on y joue, et
la partie continue ensuite sur le Redmi.
**Retour arrière :** un réglage remet le Kubb en mode Dock.

## Étape 5 : le Kubb s'utilise comme une console

- On l'allume, on choisit son profil, on joue. Pas de clavier ni de souris.
- Veille et arrêt depuis maOS et depuis son bouton. Une partie en cours est
  enregistrée avant.
- Il se rétablit seul après un plantage de l'affichage, un jeu figé ou une
  coupure de courant.
- Pas de première installation guidée : maOS ne sert que ce foyer (décidé le 2026-12-25).

**Fini quand :** la veille, le réveil et l'arrêt marchent devant la télé.

## Étape 6 : l'app « Manette » du Redmi

- Dans l'accueil du Redmi. Il s'associe une fois, puis se reconnecte seul.
- **Joueurs :** la première manette connectée est joueur 1. Le Redmi n'a plus
  de place réservée. L'ordre se change dans Manettes.
- **Home, appui court :** menu pause de la télé. **Appui long :** il redevient
  une console.
- Écran éteint pendant le jeu. Aucun bouton ne reste enfoncé si la liaison
  coupe.

**Fini quand :** une soirée à deux, Redmi et DualShock, sans réassocier.

*Fait le 2026-12-26 (associée, reconnexion seule, veille) ; la soirée à deux reste à faire.*

## Étape 7 : retirer l'ancien

*Dès que l'app « Manette » marche : pas de délai (décidé le 2026-12-25).*

- La liaison entre les deux, le Wi-Fi créé par la portable, « Diffusion »,
  l'envoi des jeux et de l'interface au Kubb.
- « Jouable sur Dock » disparaît : chaque console sait ce qu'elle peut lancer.
- Le mot « Dock » quitte l'interface et la documentation.

C'est un vrai allègement : la partie la plus fragile de maOS s'en va.

*Fait le 2026-12-26 (`docs/DECISIONS.md`).*

## Étape 8 : la suite

La Wii, d'abord avec les jeux jouables à la manette classique.

---

# L'ordre et les dépendances

```
0 Socle ──► 2 Serveur ──► 3 Redmi ──► 4 Kubb ──► 5 Usage console ──► 7 Retrait ──► 8 Wii
1 Essais ───────────────────────────► 6 Manette ─────────────────────┘
```

- **0 et 1 peuvent commencer ensemble.**
- **6 avance à part**, dès que l'essai Bluetooth a répondu. Il ne sert en
  famille qu'après l'étape 4.
- **On peut s'arrêter après n'importe quelle étape** : maOS reste cohérente.

# Les risques

| Risque | Parade |
|---|---|
| Perdre des sauvegardes pendant la migration | Copies, essai à blanc relu, comparaison une à une, rien d'effacé |
| Deux parties différentes du même jeu | Les deux gardées, choix demandé, historique |
| Le serveur tombe | Chaque console marche seule ; copie de secours chaque nuit |
| Les gros jeux ne tiennent pas sur le serveur | À décider avant l'étape 4 |
| Bluetooth et Wi-Fi se gênent | Essai de l'étape 1 |
| Une mise à jour bloque le Kubb | Retour automatique à la version d'avant |
| Un chantier long qui gêne la famille | Ancien mode conservé, rien d'installé pendant une partie |

# À décider

1. **Où ranger les gros jeux ?** Recommandé : le serveur garde les petits, et les
   gros vont directement du PC au Kubb par le réseau de la maison. Autre voie :
   agrandir le disque du serveur, avec un coût mensuel.
2. **Où va la copie de secours du serveur ?** Recommandé : sur le PC de la
   maison, plus tard aussi sur le Kubb.
3. **Un profil sans membre ?** Recommandé : chaque joueur régulier devient un
   membre ; les profils d'invités restent sur leur console.
4. **Comment installer les mises à jour ?** Recommandé : d'abord un essai par
   l'admin, puis la nuit pour la famille.
