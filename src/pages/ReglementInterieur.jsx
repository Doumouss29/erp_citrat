import React from "react";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { ArrowLeft, ChevronRight } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { useBrandLogos } from "@/lib/brandLogos";

export default function ReglementInterieurPage() {
  const navigate = useNavigate();
  const { login: citratLogo } = useBrandLogos();
  const [expandedPages, setExpandedPages] = React.useState({});

  const togglePage = (index) => {
    setExpandedPages(prev => ({
      ...prev,
      [index]: !prev[index]
    }));
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-50 via-white to-indigo-50 p-4 md:p-8">
      <div className="max-w-6xl mx-auto">
        <Button
          onClick={() => navigate(-1)}
          variant="ghost"
          className="mb-6 rounded-xl"
        >
          <ArrowLeft className="w-4 h-4 mr-2" />
          Retour
        </Button>

        <Card className="shadow-2xl border-0 bg-white overflow-hidden">
          {/* Couverture CITRAT : aucune mention juridique ni date d'approbation n'est
              reprise de l'ancien cabinet tant que le règlement CITRAT n'est pas validé. */}
          <section className="relative overflow-hidden bg-gradient-to-br from-[#091F68] via-[#123B83] to-[#176A9A] px-6 py-12 text-center text-white md:px-12 md:py-16">
            <div className="relative z-10 mx-auto max-w-3xl">
              <div className="mx-auto mb-7 flex h-28 w-48 items-center justify-center rounded-2xl bg-white p-3 shadow-lg md:h-36 md:w-60">
                <img
                  src={citratLogo}
                  alt="Logo du cabinet CITRAT"
                  className="h-full w-full object-contain"
                />
              </div>
              <p className="mb-3 text-xs font-bold uppercase tracking-[0.3em] text-[#AEDCF6]">
                Portail digital CITRAT
              </p>
              <h1 className="text-3xl font-extrabold tracking-tight md:text-5xl">
                RÈGLEMENT INTÉRIEUR
              </h1>
              <div className="mx-auto my-6 h-1 w-20 rounded-full bg-[#1FA6D0]" />
              <h2 className="text-xl font-bold md:text-3xl">CITRAT</h2>
              <p className="mx-auto mt-3 max-w-xl text-sm leading-relaxed text-[#E1EAF8] md:text-lg">
                Cabinet Ivoirien des Travaux Topographiques · Géomètre Expert
              </p>
              <div className="mx-auto mt-9 max-w-xl rounded-xl border border-white/25 bg-white/10 px-5 py-4">
                <p className="text-sm font-semibold text-white">Version CITRAT à formaliser</p>
                <p className="mt-1 text-xs leading-relaxed text-[#DBEAFE] md:text-sm">
                  Texte et approbation réglementaire en attente de vérification par le cabinet.
                </p>
              </div>
            </div>
          </section>

          {/* Les PDF historiques ne sont pas modifiés dans cette étape. */}
          <CardContent className="p-4 space-y-3 bg-white">
            <div role="note" className="rounded-xl border border-[#E6D6B0] bg-[#FFF9ED] p-4 text-left text-sm text-[#704F18]">
              <p className="font-bold">Documents historiques — non applicables en l'état à CITRAT</p>
              <p className="mt-1 leading-relaxed">
                Les pages ci-dessous proviennent de l'ancien cabinet. Elles sont conservées provisoirement pour la reprise du document et ne doivent pas être considérées comme le règlement intérieur officiel de CITRAT.
              </p>
            </div>
            {/* Pages scannées redimensionnées */}
            {[
              { url: 'https://qtrypzzcjebvfcihiynt.supabase.co/storage/v1/object/public/base44-prod/public/68dea3af6d9b2b5362a21577/69246f6d9_REGLEMENTINTERIEUR-2.pdf', title: 'Sommaire détaillé', page: 1 },
              { url: 'https://qtrypzzcjebvfcihiynt.supabase.co/storage/v1/object/public/base44-prod/public/68dea3af6d9b2b5362a21577/38627d620_REGLEMENTINTERIEUR-3.pdf', title: 'Suite du sommaire', page: 2 },
              { url: 'https://qtrypzzcjebvfcihiynt.supabase.co/storage/v1/object/public/base44-prod/public/68dea3af6d9b2b5362a21577/132f8fbb3_REGLEMENTINTERIEUR-4.pdf', title: 'Dispositions Générales', page: 3 },
              { url: 'https://qtrypzzcjebvfcihiynt.supabase.co/storage/v1/object/public/base44-prod/public/68dea3af6d9b2b5362a21577/89760480a_REGLEMENTINTERIEUR-5.pdf', title: 'Organisation Technique (1/2)', page: 4 },
              { url: 'https://qtrypzzcjebvfcihiynt.supabase.co/storage/v1/object/public/base44-prod/public/68dea3af6d9b2b5362a21577/ba68dc1d4_REGLEMENTINTERIEUR-6.pdf', title: 'Organisation Technique (2/2)', page: 5 },
              { url: 'https://qtrypzzcjebvfcihiynt.supabase.co/storage/v1/object/public/base44-prod/public/68dea3af6d9b2b5362a21577/925c125dd_REGLEMENTINTERIEUR-7.pdf', title: 'Permissions exceptionnelles', page: 6 },
              { url: 'https://qtrypzzcjebvfcihiynt.supabase.co/storage/v1/object/public/base44-prod/public/68dea3af6d9b2b5362a21577/b7ef25de2_REGLEMENTINTERIEUR-8.pdf', title: 'Congé annuel & Affectation de matériel', page: 7 },
              { url: 'https://qtrypzzcjebvfcihiynt.supabase.co/storage/v1/object/public/base44-prod/public/68dea3af6d9b2b5362a21577/22dfff62e_REGLEMENTINTERIEUR-9.pdf', title: 'Autorisation de conduire', page: 8 },
              { url: 'https://qtrypzzcjebvfcihiynt.supabase.co/storage/v1/object/public/base44-prod/public/68dea3af6d9b2b5362a21577/57bcf623b_REGLEMENTINTERIEUR-10.pdf', title: 'Délégués du personnel', page: 9 },
              { url: 'https://qtrypzzcjebvfcihiynt.supabase.co/storage/v1/object/public/base44-prod/public/68dea3af6d9b2b5362a21577/1b872bbf9_REGLEMENTINTERIEUR-11.pdf', title: 'Discipline - Interdictions', page: 10 },
              { url: 'https://qtrypzzcjebvfcihiynt.supabase.co/storage/v1/object/public/base44-prod/public/68dea3af6d9b2b5362a21577/b79c0d768_REGLEMENTINTERIEUR-12.pdf', title: 'Fautes et Sanctions disciplinaires', page: 11 },
              { url: 'https://qtrypzzcjebvfcihiynt.supabase.co/storage/v1/object/public/base44-prod/public/68dea3af6d9b2b5362a21577/76e97fa12_REGLEMENTINTERIEUR-13.pdf', title: 'Fautes et Sanctions disciplinaires (suite)', page: 12 },
              { url: 'https://qtrypzzcjebvfcihiynt.supabase.co/storage/v1/object/public/base44-prod/public/68dea3af6d9b2b5362a21577/43378c3d9_REGLEMENTINTERIEUR-14.pdf', title: 'Procédures disciplinaires', page: 13 },
              { url: 'https://qtrypzzcjebvfcihiynt.supabase.co/storage/v1/object/public/base44-prod/public/68dea3af6d9b2b5362a21577/bf0787712_REGLEMENTINTERIEUR-15.pdf', title: 'Hygiène, Sécurité, Dispositions finales', page: 14 },
              { url: 'https://qtrypzzcjebvfcihiynt.supabase.co/storage/v1/object/public/base44-prod/public/68dea3af6d9b2b5362a21577/b92c77312_REGLEMENTINTERIEUR-16.pdf', title: 'Publication et signatures', page: 15 },
              { url: 'https://qtrypzzcjebvfcihiynt.supabase.co/storage/v1/object/public/base44-prod/public/68dea3af6d9b2b5362a21577/f8745a5dc_REGLEMENTINTERIEUR-17.pdf', title: 'Validation officielle', page: 16 }
            ].map((doc, index) => (
              <div key={index} className="border-b border-slate-200 pb-3 last:border-0">
                <div className="flex items-center justify-between mb-2">
                  <div className="flex items-center gap-2">
                    <div className="w-8 h-8 rounded-lg bg-indigo-100 flex items-center justify-center">
                      <span className="text-indigo-700 font-semibold text-sm">{doc.page}</span>
                    </div>
                    <h3 className="text-base font-semibold text-slate-900">{doc.title}</h3>
                  </div>
                  <Button
                    onClick={() => togglePage(index)}
                    variant="outline"
                    size="sm"
                    className="rounded-lg text-xs px-2 py-1 h-7"
                  >
                    {expandedPages[index] ? 'Masquer' : 'Afficher'}
                  </Button>
                </div>
                {expandedPages[index] && (
                  <div className="bg-white rounded-xl border border-slate-200 overflow-hidden shadow-sm">
                    <iframe
                      src={`https://mozilla.github.io/pdf.js/web/viewer.html?file=${encodeURIComponent(doc.url)}`}
                      className="w-full"
                      style={{ height: '800px', border: 'none' }}
                      title={doc.title}
                    />
                  </div>
                )}
              </div>
            ))}
          </CardContent>

          {/* Pied de page propre à CITRAT, sans coordonnées ni validation inventées. */}
          <footer className="border-t border-[#DDE7F4] bg-[#F5F8FC] p-5 text-center text-sm text-[#42536E] md:p-7">
            <p className="font-bold text-[#091F68]">CITRAT — Cabinet Ivoirien des Travaux Topographiques · Géomètre Expert</p>
            <p className="mt-2 text-xs">
              Document en cours d'adaptation. Les références et validations de l'ancien cabinet ne sont pas reprises pour CITRAT.
            </p>
          </footer>
        </Card>
      </div>
    </div>
  );
}