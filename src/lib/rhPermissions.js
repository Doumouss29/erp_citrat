import { base44 } from "@/api/base44Client";

/** Permissions effectives provenant de l'API FastAPI (y compris les retraits individuels).
 * Ne jamais déduire le rôle RH du nom du profil : les droits viennent du serveur.
 */
export async function loadRhRights(user) {
  if (!user) return {};
  if (user.role === "admin") {
    return Object.fromEntries(["employees","leave","time","reports","documents"].map(
      key => [key, {view:true,create:true,edit:true,delete:true,export:true,approve:true,scope:"all"}]
    ));
  }
  const permissions = await base44.permissions.mine();
  return permissions?.rhcgesn || {};
}
export const hasRhRight = (rules, module, action="view") =>
  rules?.[module]?.[action] === true;
export const hasRhManagement = rules =>
  ["employees","leave","time","reports"].some(key => hasRhRight(rules,key));
