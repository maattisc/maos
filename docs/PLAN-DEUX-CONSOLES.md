# Deux consoles, une famille

État au 27 décembre 2026 : **construit.** Le Kubb et le Redmi sont deux consoles
maOS à part entière, avec la même interface, qui se retrouvent sur le serveur de
la famille. Ce document garde les règles, ce que chaque étape a donné et ce qui
reste. Le détail et les raisons : `docs/DECISIONS.md`.

## Les règles

1. **Chaque console marche seule.** Sans Internet ni serveur, on joue à tout
   ce qui est déjà dessus. Le serveur accorde, il n'autorise pas.
2. **Une sauvegarde n'est jamais écrasée en silence.** En cas de doute, on
   garde les deux et on demande.
3. **Une seule interface.** Chaque console montre ce qu'elle sait faire. Rien
   n'est écrit pour un appareil précis.
4. **On copie avant de migrer, et la migration n'efface rien.**

## Les étapes

| Étape | Ce qu'elle a donné | État |
|---|---|---|
| 0. Un socle sûr | Une console qui ne répond pas n'est jamais prise pour une neuve ; un profil supprimé se récupère ; publication après les tests seulement | Fait |
| 1. Quatre essais courts | Le Redmi en manette Bluetooth, la veille du Kubb | Faits en construisant les étapes 5 et 6 |
| 2. Le serveur de la famille | Une sauvegarde appartient à un membre et à un jeu, avec ses versions passées ; deux consoles qui ont avancé chacune : les deux sont gardées | Fait |
| 3. Le Redmi | Il prend la dernière sauvegarde au lancement d'un jeu, et demande en cas de conflit. Rien n'a été déplacé sur la console : pas de migration à relire | Fait |
| 4. Le Kubb autonome | Ses joueurs, jeux, sauvegardes et réglages, son lien avec le serveur, ses mises à jour | Fait |
| 5. Le Kubb comme une console | Veille, réveil et arrêt avec la partie enregistrée ; il se rétablit seul | Fait |
| 6. L'app « Manette » du Redmi | Associée une fois, elle se reconnecte seule | Fait |
| 7. Retirer l'ancien | Diffusion, le Wi-Fi de la portable et « Jouable sur Dock » sont partis | Fait |
| 8. La Wii | Avec les manettes GameCube, ou une télécommande imitée | Fait |

Les réglages d'une console (volume, luminosité, Wi-Fi) et ses sauvegardes
instantanées restent chez elle : les secondes dépendent de l'émulateur. Un profil
sans membre reste local.

**Les gros jeux** (GameCube, Wii) vont directement du PC au Kubb
(`tools/dock/add-game.sh`) ; le serveur garde les petits.

## Ce qui reste

- **Une soirée à deux**, Redmi et DualShock, sans réassocier.
- **La copie de secours du serveur** : il l'envoie chaque nuit sur Google Drive
  (serveur 38, `server/README.md`), une fois relié dans maOS Admin › Réglages. À
  faire : le relier, puis essayer une restauration pour de vrai.
- **Les programmes qui lancent l'affichage du Kubb** (`session.sh`, `kiosk.sh`) ne
  se mettent pas à jour seuls : seulement avec `tools/dock/install-dock.sh`.
