import { useState, useEffect, useCallback } from "react";
import RhPageHeader from "@/components/rh/RhPageHeader";
import { CalendarDays } from "lucide-react";
import { base44 } from "@/api/base44Client";
import TeamMonthCalendar from "@/components/calendar/TeamMonthCalendar";
import {
  format, startOfMonth, endOfMonth,
} from "date-fns";

// Menu « Calendrier » visible par tous : Absences & Congés Planifiés.
// Les données viennent de la fonction serveur getTeamCalendar, qui ne
// renvoie que le nom, les dates et congé/absence (aucun motif ni justificatif).
export default function CalendrierPage() {
  // Toujours le mois en cours
  const [currentMonth] = useState(new Date());
  const [events, setEvents] = useState([]);
  const [error, setError] = useState(null);

  const monthStart = startOfMonth(currentMonth);
  const monthEnd = endOfMonth(currentMonth);

  const loadEvents = async () => {
    setError(null);
    try {
      const res = await base44.rh.teamCalendar(format(monthStart, "yyyy-MM-dd"), format(monthEnd, "yyyy-MM-dd"));
      const data = res?.data ?? res;
      setEvents(Array.isArray(data?.events) ? data.events : []);
    } catch (e) {
      console.error("Erreur calendrier:", e);
      setError(e?.status === 403 ? "Vous n’avez pas accès à ces informations. Vérifiez vos droits RH et votre consentement." : "Impossible de charger le calendrier. Réessayez ou contactez l’administrateur.");
      setEvents([]);
    }
  };

  useEffect(() => {
    loadEvents();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div className="min-h-screen bg-[#F5F8FC] p-2 sm:p-6 lg:p-8">
      <div className="max-w-7xl mx-auto">
        <div className="mb-4 flex justify-end"><button type="button" onClick={loadEvents} className="rounded-lg bg-[#123B83] px-4 py-2 text-sm font-semibold text-white hover:bg-[#0D2B62]">Actualiser</button></div>
        <RhPageHeader icon={CalendarDays} eyebrow="Mon espace" title="Calendrier de l'équipe" subtitle="Congés, absences et missions du mois" />
        <TeamMonthCalendar events={events} month={currentMonth} error={error} />
      </div>
    </div>
  );
}
