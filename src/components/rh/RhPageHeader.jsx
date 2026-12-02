import React from "react";

/**
 * En-tête commun des pages de l'espace RH (charte RH-CITRAT : vert pétrole + doré).
 *
 * <RhPageHeader icon={Clock} title="Rapports de Pointage" mobileTitle="Pointages"
 *   subtitle="…" actions={<Button …/>}>
 *   {contenu optionnel sous le titre, ex. onglets}
 * </RhPageHeader>
 */
export const RH_GOLD = "#1E9CC7";
export const RH_TEAL = "#123B83";
export const RH_GRADIENT = "linear-gradient(135deg,#092B6D 0%,#123B83 70%,#1F5FBF 100%)";

// Classes d'un onglet (TabsTrigger) posé dans le bandeau : verre, actif en doré
export const RH_TAB_CLASS =
  "rounded-xl px-2 sm:px-4 py-2 sm:py-2.5 text-xs sm:text-sm font-semibold transition-all " +
  "bg-white/[0.07] ring-1 ring-white/10 text-white/80 hover:bg-white/15 hover:text-white " +
  "data-[state=active]:bg-[#EAF4FD] data-[state=active]:text-[#123B83] data-[state=active]:ring-0 data-[state=active]:shadow-lg";

// Classes du conteneur d'onglets (TabsList) posé dans le bandeau
export const RH_TABLIST_CLASS = "bg-transparent p-0 h-auto w-full flex flex-wrap gap-2";

// Bouton d'action principal sur le bandeau
export const RH_ACTION_CLASS =
  "bg-[#123B83] hover:bg-[#0D2B62] text-white font-semibold rounded-xl shadow-sm ring-1 ring-[#D6E4F6] border-0";

export default function RhPageHeader({ icon: Icon, avatar, title, mobileTitle, actions, children, className = "" }) {
  // En-tête léger : uniquement l'icône et le titre (sur-titre et sous-titre retirés à la demande)
  return (
    <header className={`mb-6 ${className}`}>
      <div className="flex flex-col sm:flex-row sm:items-center gap-3 sm:gap-4">
        <div className="flex items-center gap-3 min-w-0 flex-1">
          {avatar}
          {!avatar && Icon && (
            <span className="w-11 h-11 rounded-xl flex items-center justify-center flex-none shadow-sm" style={{ background: "#EAF4FD" }}>
              <Icon className="w-5 h-5" style={{ color: RH_TEAL }} />
            </span>
          )}
          <div className="min-w-0">
            <h1 className="text-2xl md:text-3xl font-bold leading-tight" style={{ color: RH_TEAL }}>
              {mobileTitle ? (
                <>
                  <span className="sm:hidden">{mobileTitle}</span>
                  <span className="hidden sm:inline">{title}</span>
                </>
              ) : title}
            </h1>
          </div>
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2 sm:justify-end">{actions}</div>}
      </div>
      {children && <div className="mt-4">{children}</div>}
    </header>
  );
}
