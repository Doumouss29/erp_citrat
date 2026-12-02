# ERP CITRAT — Synchronisation compte et fiche RH

## Règle de gestion

Un compte portail est distinct de sa fiche RH, mais les deux enregistrements sont reliés par `users.id → Employee.portal_user_id`.

Le profil d'accès (`AccessProfile`) possède une option explicite **Personnel interne** (`is_staff: true`, par défaut `false`). Elle détermine si une fiche RH doit être créée automatiquement.

- **Profil personnel interne** : à l'approbation de l'inscription, la création du compte et de la fiche RH est réalisée dans la même transaction SQLite.
- **Profil prestataire, consultant ou externe** : aucune fiche RH n'est créée automatiquement.
- **Compte déjà approuvé** : Administration → Inscriptions → Comptes existants → **Créer / synchroniser fiche RH**. Le bouton n'est proposé qu'aux utilisateurs actifs dont le profil a l'option Personnel interne.
- **Profil déjà existant** : aller à Administration → Profils, ouvrir le profil et activer Personnel interne. Cette modification n'entraîne pas rétroactivement de création massive ; utiliser le bouton de synchronisation pour les comptes concernés.

## Informations synchronisées

Identifiant unique, nom, prénom, e-mail, téléphone, bureau, département, profil. La fiche créée porte `rh_status: a_completer`. La position provisoire est `À compléter par les RH`.

Le service RH complète notamment la fonction, la date d'embauche, le type de contrat et les données de carrière.

La synchronisation des champs de compte **n'écrase pas** la fonction, le contrat, la date d'embauche ni les soldes de congés saisis par RH.

Lorsque le bureau du compte est modifié par l'administration, le champ `Employee.office` est mis à jour. La liaison RH est idempotente : plusieurs appels ne doivent pas multiplier les fiches pour un même utilisateur.

Pour les anciennes fiches sans lien explicite, le moteur recherche une correspondance exacte de l'adresse e-mail. Si plusieurs fiches peuvent correspondre, il refuse le rapprochement et demande une correction humaine pour éviter une mauvaise fusion.

## Déploiement

```bash
cd /opt/apps/erp_citrat
git pull origin main
sudo docker compose -p erp_citrat up -d --build
sudo docker compose -p erp_citrat ps
curl -fsS http://127.0.0.1:8088/api/health
```

Ne pas effacer le volume SQLite ni les données utilisateur. Aucun changement de la configuration Brevo n'est nécessaire.

## Validation

1. Créer un profil « Personnel CITRAT » et cocher Personnel interne.
2. Approuver une inscription avec ce profil et un bureau existant.
3. Vérifier la fiche dans RH-CITRAT et la mention « À compléter » dans ses données.
4. Mettre à jour la fonction de l'employé, puis le bureau du compte : la fonction doit rester identique tandis que le bureau suit l'affectation.
5. Pour un profil externe (`is_staff:false`), vérifier qu'aucune fiche Employee n'est créée.
6. Pour un ancien compte Agent, cocher Personnel interne dans son profil puis utiliser le bouton de synchronisation. Vérifier que les appels répétés ne produisent pas de doublon.

Tests d'intégration : `python -m unittest backend.test_hr_link -v`.

## Limites

L'existence d'une fiche RH **n'accorde pas automatiquement** des permissions sur RH-CITRAT. Les accès restent pilotés par la matrice RBAC configurée dans le profil.

La gestion des parcours RH métier (contrats, signature, fin de contrat et sorties) conserve ses règles et ses éventuelles fonctions non migrées depuis Base44. Un changement du profil vers externe ne supprime pas automatiquement une ancienne fiche RH : une vérification RH est nécessaire.
