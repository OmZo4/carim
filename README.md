<p align="center"><img src="assets/logo.png" alt="CARim" width="520"></p>

**CARim** cherche toutes les 15 minutes les voitures électriques et hybrides rechargeables
à petit prix (moins de 10 000 €, moins de 5 ans, pour le FCR Tunisie) en France, Allemagne,
Belgique, Luxembourg et Pays-Bas, et envoie chaque nouvelle annonce sur WhatsApp.

- Sites : AutoScout24, Leboncoin et Aramis Auto (mobile.de bloque les robots, désactivé).
- Aucun doublon : chaque voiture n'est envoyée qu'une fois, même après un redémarrage.
- Filtres dans « Réglages » : prix, âge, km, distance, pays, marques, modèles.
- Envoi depuis le WhatsApp de l'utilisateur (WhatsApp Web, code QR scanné une seule fois),
  vers lui-même et/ou une autre personne. Alerte WhatsApp en cas de problème.
- Mise à jour automatique depuis ce dépôt (deux fois par jour).

## Installer (Windows)

1. Télécharger le zip, clic droit > Extraire tout.
2. Double-cliquer sur `Installer CARim.bat`. Python et tout le reste s'installent tout seuls.
3. Scanner le code QR WhatsApp avec le téléphone.

Voir [LISEZ-MOI.txt](LISEZ-MOI.txt).

## Publier une nouvelle version

1. Modifier le code.
2. Augmenter `__version__` dans `carim/__init__.py` **et** `version` dans `version.json` (même numéro).
3. Pousser sur `main`. Les PC équipés de CARim se mettent à jour dans les 12 heures.

`defaults.json` (numéro d'alerte privé) n'est jamais dans ce dépôt : il est ajouté au zip
d'installation et n'est jamais écrasé par les mises à jour.
