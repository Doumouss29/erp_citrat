# ERP CITRAT — État de la migration Base44 → FastAPI / SQLite
_Date du contrôle : 2026-12-02 — branche `main`_

## Architecture cible

- Frontend React/Vite et application PWA avec charte CITRAT.
- API FastAPI et stockage SQLite dans le volume Docker propre à `erp_citrat`.
- Authentification par sessions sécurisées et profils `AccessProfile`.
- Autorisations RBAC `application/module/action/scope` vérifiées sur le backend.
- Comptes `users` reliés à `Employee.portal_user_id`, sans duplication.
- Nginx et Traefik existants, sans modification de Merifield.
- Outbox SMTP en SQLite, worker dédié pour Brevo, notifications privées.

## Fonctions migrées et vérifiées par tests

| Origine Base44 | Nouvelle implémentation | Statut |
|---|---|---|
| `rhRequest` | `backend/rh_workflow.py` | Migré : dépôt, retrait, décisions, contrôles RBAC, conservation des paliers configurés |
| `pointage` | `backend/pointage.py` | Migré : terminal, code salarié, heures, pauses, journée de travail |
| `syncEmployeeEmail` | `backend/rh_workflow.py` | Migré : propagation contrôlée depuis la fiche Employee |
| `syncLeaveBalances` | `backend/rh_workflow.py` | Migré : recalcul administrateur, quotas explicitement configurés uniquement |
| `updateUserAccess` | `backend/main.py` | Migré : contrôle administrateur et synchronisation des affectations |
| `getTeamCalendar` | `GET /api/rh/team-calendar` | Remplacé par API SQLite avec périmètre RH |
| `linkEmployeeOnLogin` | `POST /api/rh/ensure-my-employee` | Remplacé par liaison idempotente et sécurisée |
| Configuration des validateurs | `GET /api/rh/workflow/validators` | Lecture RBAC, écriture réservée à l'administration |
| Notification RH | `Notification` + worker SMTP | Notifications internes et envois asynchrones via Brevo, sous réserve de configuration SMTP valide |

Les fichiers sources Base44 sont conservés comme références historiques. Ils ne constituent pas des fonctions exécutées sur le VPS.

## Fonctions métier non encore totalement migrées

Le dépôt conserve **46 fonctions Base44 historiques**. Les fonctions suivantes requièrent un portage distinct, et les appels vers une fonction non migrée doivent continuer à recevoir un HTTP 501 explicite :

**Administration et comptes :** `acceptInvitation`, `assignUserToBureau`, `deleteMyAccount`, `holdNewAccount`, `requestPortalAccess`, `syncUserBureau` (certaines actions équivalentes existent déjà via l'API native, mais les anciennes signatures ne sont pas toutes compatibles).

**RH et services transversaux :** `reassignApprovers`, `exportDashboardPDF`, `exportRapportHebdomadairePdf`, `genererAttestations`, `mergePdfsInOrder`, `downloadCoverAndDocs`.

**CITRAT-BOARD et finance :** `caisseOperation`, `generateRapportPDF`, `cleanupDoublons`.

**E-cadastre et E-guide :** `cleanupEguideOrphelins`, `deleteLotissement`, `exportCollectePdf`, `exportCollecteWord`, `exportPhotosPDF`, `generateMissingDossierReferences`, `genererGuide`, `importAttributaires`, `importEguideData`, `importLotissements`, `importShapefile`, `migrateEguideLotissements`, `normalizeLotTf`, `processAttributairesCSV`, `reassignSectionsBediala`, `restoreEguideLotissements`.

**HSE, CSST et assistance :** `alertNewHSEEvent`, `exportHSEPDF`, `hseGalleryPhoto`, `hseRapport`, `migrateHSEPhotos`, `sendAlertToResponsables`, `sendTicketEmail`, `coproAutoProfil`.

Certains appels peuvent déjà être remplacés par des routes CRUD natives, mais **il ne faut pas assimiler une page qui s'affiche à une fonctionnalité entièrement migrée**.

## Critères de recette avant production

1. **Administration :** création et approbation d'un compte, bureau et profil, sans droits implicites.
2. **Personnel :** création automatique d'une fiche RH, rattachement d'anciens comptes, consultation restreinte par bureau, modification des données RH.
3. **Demandes RH :** dépôt, prévention des doublons et chevauchements, validation/refus, historiques, rejets des décisions par soi-même.
4. **Pointage :** enregistrement par terminal actif de son bureau, respect de la séquence, pauses, calcul des journaux, absence d'accès d'un bureau à un autre.
5. **Communication :** notification privée, queue SMTP, envoi Brevo, reprise sur échec.
6. **Exports, imports et autres applications :** aucune annonce « prêt pour production » tant que leurs parcours n'ont pas fait l'objet de tests métier.

## Consignes de déploiement

- Sauvegarder impérativement la base SQLite persistante avant la mise à jour.
- Exécuter les tests GitHub Actions et vérifier qu'ils sont entièrement verts.
- Déployer par `git pull origin main` puis `sudo docker compose -p erp_citrat up -d --build`.
- Vérifier `api`, `web` et `notification-worker` avec `sudo docker compose -p erp_citrat ps`.
- Ne jamais exécuter `docker compose down -v` sur un client.
- Tester avec trois comptes : administrateur, responsable RH Abidjan, agent Abidjan ; idéalement ajouter un compte RH Bouaké pour les tests d'isolation.

Cette migration est **progressive**. La couche RH + pointage est la priorité migrée dans la phase actuelle ; les autres applications ne sont pas encore déclarées terminées.
