# Longform YouTube Video Spec
_Senast uppdaterad: 2026-03-14_

## Översikt
- **Format:** Faceless, AI-genererad, longform (~40 min)
- **Kanal:** Ny longform-kanal (nisch ej bestämd ännu)
- **Mål:** $5K/månad

---

## Videostruktur

### Segment 1: Intro (0:00 – 2:00)
- **Känsla:** Uppbyggande, energifyllt, trailer-känsla
- **Media:** 60% video, 40% Flux-bilder
  - Pexels/Pixabay först — men BARA om det är riktigt bra match på keywords
  - Annars Kling AI-video (~$0.14/klipp)
- **Ljud:** Uppbyggande musik, ljudeffekter (whoosh, impacts etc)
- **Keywords:** Specifika, nischade — inte generiska
- **Manus-regler:**
  - Börja med stark hook (fråga, fact eller påstående som skapar nyfikenhet)
  - Korta meningar, hög energi
  - Bygger spänning mot vad som kommer
  - Lovar tittaren något värdefullt
  - Nästan som copywriting

### Segment 2: Övergång (2:00 – 5:00)
- **Känsla:** Gradvis nervarv från intro-energin
- **Media:** Långsam övergång från video → mer bilder
- **Bilder:** Bra pan/zoom, matchar exakt vad som sägs i varje scen
- **Manus:** Börjar gå mot berättande stil

### Segment 3: Body (5:00 – slut, ~35 min)
- **Känsla:** Lugnt, satisfying, dokumentär
- **Media:**
  - Mest Flux-bilder med pan/zoom ($0 lokalt)
  - En passande video var 3:e minut (Kling AI-video)
  - Beroende på nisch: chill bakgrundsvideo ELLER satisfying bilder
  - Färre scenbyten, lugnare flow
- **Ljud:** Ambient, lugn musik
- **Manus-regler:**
  - Längre meningar, djupare förklaringar
  - Berättande, dokumentär-narration
  - Tittaren ska känna att de lär sig något

---

## Kostnad per video (estimat)

| Post | Kostnad |
|---|---|
| Claude (manus) | ~$0.30 |
| Flux bilder (lokalt) | $0 |
| Kling AI-video (~27 klipp) | ~$4 |
| Kokoro TTS (lokalt) | $0 |
| Pexels/Pixabay stock | $0 |
| **Totalt** | **~$4.30/video** |

_Om Pexels matchar bra i introt kan det sjunka till ~$2–3/video._

Vid 5 videos/vecka = ~$86/mån.

---

## Pipeline-implementation (TODO när nisch är klar)

- [ ] Dela upp pipeline i segment: intro / övergång / body
- [ ] Varje segment har egna regler för media, musik, keywords
- [ ] Intro: hårdare krav på Pexels-matchning, fallback till Kling
- [ ] Intro-manus: separat LLM-prompt (copywriting-stil)
- [ ] Body-manus: separat LLM-prompt (dokumentär-stil)
- [ ] Ljudeffekter i introt (whoosh, impacts)
- [ ] Kling AI-video integration (fal.ai)
- [ ] Flux lokalt istället för fal.ai för bilder
- [ ] Video var 3:e minut genom hela bodyn
- [ ] Satisfying bilder med pan/zoom (anpassas efter nisch)

---

## Lokal setup (klar)
- ✅ Python 3.11 installerat
- ✅ PyTorch med CUDA (RTX 3060 Ti)
- ✅ diffusers + Flux.1-schnell (gen.py i workspace)
- ⏳ Flux-modell (~23GB) — ladda ner innan implementation
