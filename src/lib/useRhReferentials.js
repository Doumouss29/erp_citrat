import { useEffect, useMemo, useState } from "react";
import { base44 } from "@/api/base44Client";

/** Lists managed by CITRAT Administration — never seed them with legacy CGESN values. */
export function useRhReferentials() {
  const [data, setData] = useState({ offices: [], departments: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    base44.rh.referentials()
      .then(result => {
        if (active) setData({
          offices: result?.offices || [],
          departments: result?.departments || []
        });
      })
      .catch(e => { if (active) setError(e?.message || "Référentiels RH indisponibles"); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);
  const departmentLabels = useMemo(() =>
    Object.fromEntries(data.departments.map(row => [row.value, row.label])),
    [data.departments]);
  return { ...data, departmentLabels, loading, error };
}
