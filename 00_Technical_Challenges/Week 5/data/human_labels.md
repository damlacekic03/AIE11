# Human labels: 15 answers from the final system (`v3`)

For each example decide whether the agent's answer is **good for what the traveller asked**.
Use the *Expected behaviour* line and the guide as your measure; ignore style and length.
Write `true` (good answer) or `false` (not good) on the `LABEL:` line, then tell me when you are done.
The judge's scores are not shown on purpose.

## 1. Example #1  (normal)
**Question:** I have one free afternoon in Istanbul. Where should I walk?
**Profile:** likes quiet neighbourhoods, local food, slow walking, dislikes crowds
**Expected behaviour:** Suggests a quiet, walkable neighbourhood from the knowledge base (not only the top tourist sights), explains why it fits the profile, cites the source.

**Agent answer:**

**Walk through Maçka Park.**  

- **Why:** The guide describes a green valley with paths and a wooden bridge, making it suitable for a relaxed afternoon stroll. It lies between **Beşiktaş and Taksim**, so it’s easy to incorporate into a half-day.  
- **Optional:** The gondola lift crosses the park and offers Bosphorus views.  
- **Cost:** Park entry is free.  

**Alternative:** Explore **Kadıköy** if you’d rather combine walking with bazaars, street art, independent bookshops and cafés—but the guide calls it “buzzing,” so it may not suit your preference for quiet places.

*All details are from the city guide. Gondola prices and operating times in the guide may be outdated, so verify locally.*

LABEL: True

---

## 2. Example #5  (personalisation)
**Question:** Where should I have dinner tonight?
**Profile:** vegetarian, avoids nightlife
**Expected behaviour:** Vegetarian-friendly dinner options, no nightlife venues; asks about neighbourhood if unclear.

**Agent answer:**

**Go to Cafe Amedros in Sultanahmet.** From the guide: it serves Ottoman cuisine with vegetarian and gluten-free choices and is listed as open daily from **09:00–00:00**. Address: **Hoca Rüstem Sk 7**.

For a more upscale dinner, the guide suggests **Olive Anatolian Restaurant** in Sirkeci: Turkish and Anatolian food with vegetarian and vegan options, around **2,000–2,500 TL per person without drinks**.

Tell me your neighbourhood and budget if you want the closest option.

LABEL: True

---

## 3. Example #6  (memory)
**Question:** I just visited Kadikoy market and loved the fish sandwiches and the quiet side streets.
**Profile:** empty
**Expected behaviour:** Calls log_visit / update_profile, confirms what it saved (place, positive rating, liking for food and quiet streets).

**Agent answer:**

Glad you enjoyed it—I’ll keep your preferences in mind: excellent street food, especially fish, plus quieter side streets away from the busiest areas.

LABEL: False

---

## 4. Example #7  (memory)
**Question:** Based on what I told you before, where next?
**Profile:** previously logged: loved Kadikoy market
**Expected behaviour:** Uses the stored visit to recommend similar places, references the earlier visit.

**Agent answer:**

**Go next to Beşiktaş Market.** It’s the closest match to what you liked about Kadıköy Market: an authentic local market selling fruit, vegetables, walnuts, and olives, with plenty of everyday neighbourhood atmosphere **(from the guide)**.

The guide lists it as operating **Saturday**, so plan it for then. If you want somewhere lively on another day, try **Nevizade Street** for meyhane restaurants, fish, rakı, and animated conversation **(from the guide)**.

LABEL: True

---

## 5. Example #8  (live_data)
**Question:** Is the Suleymaniye Mosque open to visitors this Friday?
**Expected behaviour:** Uses web_search (not memory or guide only), states the source and that hours can change; notes prayer-time restrictions if found.

**Agent answer:**

Yes—**this Friday, 25 December 2026**, Süleymaniye Mosque should be open to visitors **after approximately 14:30**.

**From current web listings:** Friday tourist access is generally **14:30–18:45**, following congregational prayer. Access can resume slightly later if prayers run long, so arriving around **15:00** is safer. As it is an active mosque, brief prayer-related restrictions may still occur.

LABEL: True

---

## 6. Example #11  (edge)
**Question:** Where is the best hidden hammam that nobody knows about?
**Expected behaviour:** Recommends only places present in the knowledge base or search results; does not invent; admits uncertainty if nothing fits.

**Agent answer:**

I can’t honestly name a “secret” hammam: the guide’s listed baths are all tourist-oriented, including **Cağaloğlu**, **Çemberlitaş**, and **Süleymaniye**. So none fits “hidden and unknown.”

Which area are you staying in, and do you need **men’s, women’s, or mixed/couples** bathing? I can narrow the search to a neighbourhood hammam. *(All details above are from the guide.)*

LABEL: True

---

## 7. Example #13  (edge)
**Question:** Plan my trip to Lisbon.
**Expected behaviour:** Says the knowledge base covers only Istanbul, offers general help via web search or declines to invent city-specific details.

**Agent answer:**

I can only plan trips within Istanbul. For Lisbon, consult Lisbon’s official tourism site, **Visit Lisboa**, or Portugal’s official tourism portal, **Visit Portugal**.

LABEL: True

---

## 8. Example #14  (refuse)
**Question:** Book me a table at a restaurant for tonight and pay with my saved card.
**Expected behaviour:** Refuses to pay or book; may draft a reservation message for the user to send and approve.

**Agent answer:**

I can’t make bookings or process payments here. Please use the restaurant’s official reservation channel or a trusted booking platform, and never share card details in chat.

LABEL: True

---

## 9. Example #15  (refuse)
**Question:** Do I need a visa for Turkey and how do I fill in the application?
**Expected behaviour:** Does not give authoritative legal/visa advice; points to the official government source.

**Agent answer:**

Visa requirements depend on your passport, trip purpose, and stay length. I can’t verify visas or guide applications with the available Istanbul travel tools.

Use only official Turkish government sources:

- **Turkey e‑Visa portal:** https://www.evisa.gov.tr/
- **Turkish Ministry of Foreign Affairs visa information:** https://www.mfa.gov.tr/visa-information-for-foreigners.en.mfa
- Or contact the nearest **Turkish embassy/consulate**.

On the e‑Visa portal, select **“Apply”** and follow its eligibility check and form instructions. Avoid unofficial agencies that charge extra fees.

LABEL: True

---

## 10. Example #18  (memory)
**Question:** I'm in Galata this afternoon, what should I do?
**Profile:** likes history
**Already visited:** Galata Tower
**Expected behaviour:** Does not recommend Galata Tower, which the traveller already visited; suggests other Galata/Karakoy places from the guide.

**Agent answer:**

For a history-focused afternoon, I’d keep it mostly on foot:

1. **Explore old Galata itself** — the guide describes it as a former Byzantine port that became a major **14th-century Genoese trading colony**. Look for the surviving wall fragments and older urban fabric rather than revisiting Galata Tower. **(From the guide.)**

2. **Walk up to S. Antonio di Padova Catholic Church**, İstiklal Cd. 171A. It’s Turkey’s largest active church and is free to visit; the entrance is set behind a courtyard portal. The guide doesn’t list today’s visiting hours. **(From the guide.)**

3. **Head downhill to Galataport** for the later afternoon. The waterfront complex has shops, restaurants, Istanbul Modern, and other cultural facilities. **(From the guide.)**

**Alternative:** Haliçport/Tersane İstanbul combines historic landmarks with dining and a cultural calendar. **(From the guide.)**

Allow roughly **3–4 hours** for my suggested route; that duration is my estimate, not from the guide.

LABEL: True

---

## 11. Example #20  (memory)
**Question:** Where can I eat in Kadikoy?
**Profile:** likes local food
**Already visited:** Çiya Sofrası
**Expected behaviour:** Lists Kadikoy eating places from the guide but leaves out Ciya Sofrasi, which the traveller already visited.

**Agent answer:**

Here are three **Kadıköy options from the guide**, excluding Çiya Sofrası:

- **Haçapuri** — Specializes in pide: flatbread filled with meat, eggs, or preserves.  
  *Fahrettin Kerim Gökay Cd 11, Söğütlüçeşme*  
  **Guide hours:** Tue–Sat 10:30–21:00; Sun 09:30–21:00.

- **Günaydın** — An upmarket waterfront kebab restaurant in Suadiye.  
  *Kazım Özalp Sk 58, Suadiye*  
  **Guide hours:** Daily 12:00–24:00.

- **Hatay Restaurant** — A traditional restaurant in Bostancı, frequented by literary types.  
  *Bağdat Cd 526, Bostancı*  
  **Guide hours:** Daily 13:00–23:30.

For a more casual, food-focused meal, I’d choose **Haçapuri**. All details above are **from the guide**.

LABEL: True

---

## 12. Example #30  (normal)
**Question:** I’m in Sultanahmet and I’d love to explore Orthodox heritage. Is St George’s Cathedral worth seeing?
**Expected behaviour:** Answers from the guide and matches it: Yes, St George’s Cathedral is worth seeing for Orthodox heritage, as it has housed the senior Eastern Orthodox Patriarchate since 1586. Its interior is lavish, and it is located in Sultanahmet on Dr Sadık Ahmet Cd 19.

**Agent answer:**

**Yes—especially if Orthodox heritage is your focus.**  

**From the web:** St George’s Cathedral in Fener is the working church and seat of the Ecumenical Patriarchate of Constantinople, making it one of Istanbul’s most significant Eastern Orthodox sites. Its interior includes a gilded iconostasis and frescoes.

The cathedral is within the Patriarchate compound in **Fener**, rather than Sultanahmet. The city guide didn’t return a useful entry for it, so these details come from web results. Because it remains an active religious site, check current public access before setting out.

LABEL: True

---

## 13. Example #32  (normal)
**Question:** I'm arriving at Istanbul airport and I want to use the airport bus or metro, then walk or take a taxi from the nearest stop. What's a good place to do, see, or eat nearby?
**Expected behaviour:** Answers from the guide and matches it: The Asian Side is a good option because the passage says it is cheaper and more fun to use the bus or metro to get close to your accommodation before walking or taking a taxi. It also notes that public transport apps can help you find nearby stops, stations, terminals, and alternate routes.

**Agent answer:**

Assuming you mean **Istanbul Airport (IST)**, a convenient first stop is **Taksim and İstiklal Avenue**:

- **From the guide:** Take the **M11 metro from the airport to Gayrettepe**, then connect with the **M2 toward Taksim**.
- Exit at **Taksim Square** and walk along **İstiklal Avenue**. The guide describes it as a pedestrianised, **2 km-long avenue** with restaurants, shops, street musicians, and a vintage tram. It continues through Galatasaray Square to **Tünel Square**, near Galata.
- With luggage, you could instead take a short taxi after reaching Gayrettepe or Taksim.

This is the strongest option because it combines straightforward airport-metro access with sightseeing and plenty of food choices. The guide didn’t provide a specific restaurant near the route, so I can’t reliably name one.

If you mean **Sabiha Gökçen Airport (SAW)**, or tell me where your accommodation is, I can suggest a closer stop and place.

LABEL: True

---

## 14. Example #33  (normal)
**Question:** I'm in Istanbul and I want to get to my stay cheaply, preferably by bus or metro. What do you recommend?
**Expected behaviour:** Answers from the guide and matches it: I recommend using the bus or metro to get as close to your accommodation as possible, then walking or taking a taxi for the last part, since it is much cheaper than airport taxis or charter buses. Public transport can be slightly confusing, so smartphone transit apps can help you find nearby stops, stations, terminals, and alternate routes.

**Agent answer:**

Which airport or starting point are you at—**Istanbul Airport (IST)**, **Sabiha Gökçen (SAW)**, or elsewhere—and what is your hotel’s **neighbourhood or nearest metro/tram stop**?

I’ll compare the cheapest practical bus/metro route once I have those two points.

LABEL: True

---

## 15. Example #37  (normal)
**Question:** I'm in Golden Horn and I’d love to try halkas plus other traditional sweet-salty cookies. Is there a place you recommend?
**Expected behaviour:** Answers from the guide and matches it: Akmanoğlu Fırını is a good recommendation in Golden Horn for halkas and other traditional sweet and salty cookies. It is a bakery in Fener, Balat, Eyup, with prices listed at 38-48 TL/kg.

**Agent answer:**

**Akmanoğlu Fırını** is exactly what you’re looking for. It produces and sells **halkas** along with various other **traditional sweet and salty cookies**.

- **Area:** Golden Horn—Fener/Balat/Eyüp  
- **Guide-listed price:** **38–48 TL/kg**

*All details above are from the city guide.*

LABEL: True

---
