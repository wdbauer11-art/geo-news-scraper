"""
Wortlisten für die Analyse: Länder, Organisationen, Personen, Themen, Ereignis-Signale, Eskalation.

So funktioniert's:
- NAMEN (Länder/Organisationen/Personen) werden mit Groß-/Kleinschreibung gesucht ("US" ja, "us" nein)
  und gelten in jeder Sprache. Ein angehängtes "s" (Genitiv/Plural: "Russlands", "Israelis") passt automatisch.
- STÄMME (letzte Spalte bei Ländern) sind deutsche Adjektive in Kleinschreibung; Endungen werden ergänzt
  ("russisch" findet russische, russischen, Russischer, ...).
- THEMEN, SIGNALE und ESKALATION sind reguläre Ausdrücke ohne Groß-/Kleinschreibung, getrennt nach
  Sprache. "\\w*" heißt "beliebige Endung". Bitte nur (?:...)-Gruppen verwenden, keine (...)-Gruppen.

Personen und Parteien veralten: Die Liste ist eine Beobachtungsliste – ergänze, wen du verfolgen willst.
Nach Änderungen alte Artikel neu auswerten:  py geo_news.py analysieren
"""

# Code | Anzeigename | Namen (Groß-/Kleinschreibung zählt) | deutsche Adjektiv-Stämme
LAENDER = """
US | USA | USA, US, U.S., U.S.A., United States, America, American, Vereinigte Staaten, Vereinigten Staaten, Amerika, Washington, White House, Weißes Haus, Weißen Haus, Pentagon | amerikanisch, us-amerikanisch
CA | Kanada | Canada, Canadian, Kanada, Ottawa | kanadisch
MX | Mexiko | Mexico, Mexican, Mexiko | mexikanisch
GL | Grönland | Greenland, Grönland, Nuuk | grönländisch
CU | Kuba | Cuba, Cuban, Kuba, Havana, Havanna | kubanisch
PA | Panama | Panama, Panamanian | panamaisch
HT | Haiti | Haiti, Haitian | haitianisch
VE | Venezuela | Venezuela, Venezuelan, Caracas | venezolanisch
CO | Kolumbien | Colombia, Colombian, Kolumbien, Bogotá, Bogota | kolumbianisch
EC | Ecuador | Ecuador, Ecuadorian | ecuadorianisch
BR | Brasilien | Brazil, Brazilian, Brasilien, Brasília, Brasilia | brasilianisch
AR | Argentinien | Argentina, Argentine, Argentinian, Argentinien, Buenos Aires | argentinisch
CL | Chile | Chile, Chilean, Santiago de Chile | chilenisch
GB | Großbritannien | United Kingdom, UK, U.K., Britain, British, Great Britain, Northern Ireland, Großbritannien, Vereinigtes Königreich, Vereinigten Königreich, Nordirland, Briten, Downing Street | britisch
IE | Irland | Ireland, Irish, Irland, Dublin | irisch
FR | Frankreich | France, French, Frankreich, Franzosen, Élysée, Elysee | französisch
DE | Deutschland | Germany, German, Deutschland, Bundesrepublik, Bundesregierung, Kanzleramt, Berlin | deutsch
IT | Italien | Italy, Italian, Italien | italienisch
ES | Spanien | Spain, Spanish, Spanien | spanisch
PT | Portugal | Portugal, Portuguese, Lisbon, Lissabon | portugiesisch
NL | Niederlande | Netherlands, Dutch, Niederlande, Holland | niederländisch
BE | Belgien | Belgium, Belgian, Belgien | belgisch
CH | Schweiz | Switzerland, Swiss, Schweiz, Schweizer | schweizerisch
AT | Österreich | Austria, Austrian, Österreich, Vienna, Wien | österreichisch
PL | Polen | Poland, Polish, Polen, Warsaw, Warschau | polnisch
CZ | Tschechien | Czech Republic, Czechia, Czech, Tschechien, Prague, Prag | tschechisch
SK | Slowakei | Slovakia, Slovak, Slowakei, Bratislava | slowakisch
HU | Ungarn | Hungary, Hungarian, Ungarn, Budapest | ungarisch
RO | Rumänien | Romania, Romanian, Rumänien, Bucharest, Bukarest | rumänisch
MD | Moldau | Moldova, Moldovan, Moldau, Republik Moldau, Chisinau, Chișinău | moldauisch
BG | Bulgarien | Bulgaria, Bulgarian, Bulgarien | bulgarisch
GR | Griechenland | Greece, Greek, Griechenland, Athens, Athen | griechisch
CY | Zypern | Cyprus, Cypriot, Zypern | zypriotisch
RS | Serbien | Serbia, Serbian, Serbien, Belgrade, Belgrad | serbisch
XK | Kosovo | Kosovo, Kosovar, Pristina | kosovarisch
BA | Bosnien-Herzegowina | Bosnia, Bosnian, Bosnien, Sarajevo | bosnisch
SE | Schweden | Sweden, Swedish, Schweden, Stockholm | schwedisch
FI | Finnland | Finland, Finnish, Finnland, Helsinki | finnisch
NO | Norwegen | Norway, Norwegian, Norwegen, Oslo | norwegisch
DK | Dänemark | Denmark, Danish, Dänemark, Copenhagen, Kopenhagen | dänisch
EE | Estland | Estonia, Estonian, Estland, Tallinn | estnisch
LV | Lettland | Latvia, Latvian, Lettland, Riga | lettisch
LT | Litauen | Lithuania, Lithuanian, Litauen, Vilnius | litauisch
UA | Ukraine | Ukraine, Ukrainian, Ukrainer, Kyiv, Kiev, Kiew, Crimea, Krim, Donbas, Donbass, Donetsk, Donezk, Luhansk, Kharkiv, Charkiw, Odesa, Odessa, Zaporizhzhia, Saporischschja, Kherson, Cherson | ukrainisch
RU | Russland | Russia, Russian, Russland, Russen, Moscow, Moskau, Kremlin, Kreml | russisch
BY | Belarus | Belarus, Belarusian, Weißrussland, Minsk | belarussisch
GE | Georgien | Georgien, Georgian, Tbilisi, Tiflis | georgisch
AM | Armenien | Armenia, Armenian, Armenien, Yerevan, Eriwan | armenisch
AZ | Aserbaidschan | Azerbaijan, Azerbaijani, Aserbaidschan, Baku | aserbaidschanisch
KZ | Kasachstan | Kazakhstan, Kazakh, Kasachstan, Astana | kasachisch
TR | Türkei | Turkey, Türkiye, Turkish, Türkei, Ankara | türkisch
IL | Israel | Israel, Israeli, Tel Aviv, Knesset | israelisch
PS | Palästinensergebiete | Palestine, Palestinian, Palästina, Palästinenser, Gaza, Gazastreifen, Gaza Strip, West Bank, Westjordanland, Ramallah | palästinensisch
LB | Libanon | Lebanon, Lebanese, Libanon, Beirut | libanesisch
SY | Syrien | Syria, Syrian, Syrien, Damascus, Damaskus | syrisch
IQ | Irak | Iraq, Iraqi, Irak, Baghdad, Bagdad | irakisch
IR | Iran | Iran, Iranian, Tehran, Teheran | iranisch
JO | Jordanien | Jordanien, Jordanian, Amman | jordanisch
SA | Saudi-Arabien | Saudi Arabia, Saudi, Saudi-Arabien, Riyadh, Riad | saudisch, saudi-arabisch
AE | Vereinigte Arabische Emirate | United Arab Emirates, UAE, Emirati, Vereinigte Arabische Emirate, Vereinigten Arabischen Emirate, VAE, Abu Dhabi, Dubai | emiratisch
QA | Katar | Qatar, Qatari, Katar, Doha | katarisch
OM | Oman | Oman, Omani, Muscat, Maskat | omanisch
YE | Jemen | Yemen, Yemeni, Jemen, Sanaa | jemenitisch
EG | Ägypten | Egypt, Egyptian, Ägypten, Cairo, Kairo | ägyptisch
LY | Libyen | Libya, Libyan, Libyen, Tripoli, Tripolis | libysch
TN | Tunesien | Tunisia, Tunisian, Tunesien | tunesisch
DZ | Algerien | Algeria, Algerian, Algerien, Algiers, Algier | algerisch
MA | Marokko | Morocco, Moroccan, Marokko, Rabat | marokkanisch
SD | Sudan | Sudan, Sudanese, Khartoum, Khartum | sudanesisch
SS | Südsudan | South Sudan, Südsudan | südsudanesisch
ET | Äthiopien | Ethiopia, Ethiopian, Äthiopien, Addis Ababa, Addis Abeba | äthiopisch
ER | Eritrea | Eritrea, Eritrean | eritreisch
SO | Somalia | Somalia, Somali, Mogadishu, Mogadischu | somalisch
KE | Kenia | Kenya, Kenyan, Kenia, Nairobi | kenianisch
NG | Nigeria | Nigeria, Nigerian, Abuja | nigerianisch
NE | Niger | Niger, Niamey | nigrisch
ML | Mali | Mali, Malian, Bamako | malisch
BF | Burkina Faso | Burkina Faso, Ouagadougou | burkinisch
TD | Tschad | Tschad, Chadian | tschadisch
CD | DR Kongo | Democratic Republic of Congo, Democratic Republic of the Congo, Congo, DRC, DR Congo, Kongo, Kinshasa, Goma | kongolesisch
RW | Ruanda | Rwanda, Rwandan, Ruanda, Kigali | ruandisch
ZA | Südafrika | South Africa, South African, Südafrika, Pretoria | südafrikanisch
AF | Afghanistan | Afghanistan, Afghan, Kabul | afghanisch
PK | Pakistan | Pakistan, Pakistani, Islamabad | pakistanisch
IN | Indien | India, Indian, Indien, New Delhi, Neu-Delhi, Delhi | indisch
BD | Bangladesch | Bangladesh, Bangladeshi, Bangladesch, Dhaka | bangladeschisch
CN | China | China, Chinese, Chinesen, Beijing, Peking | chinesisch
TW | Taiwan | Taiwan, Taiwanese, Taipei, Taipeh | taiwanisch
HK | Hongkong | Hong Kong, Hongkong | hongkongisch
JP | Japan | Japan, Japanese, Japaner, Tokyo, Tokio | japanisch
KP | Nordkorea | North Korea, North Korean, Nordkorea, Pyongyang, Pjöngjang, DPRK | nordkoreanisch
KR | Südkorea | South Korea, South Korean, Südkorea, Seoul | südkoreanisch
VN | Vietnam | Vietnam, Vietnamese, Hanoi | vietnamesisch
TH | Thailand | Thailand, Thai, Bangkok | thailändisch
KH | Kambodscha | Cambodia, Cambodian, Kambodscha, Phnom Penh | kambodschanisch
MM | Myanmar | Myanmar, Burma, Burmese | myanmarisch
PH | Philippinen | Philippines, Philippine, Filipino, Philippinen, Manila | philippinisch
ID | Indonesien | Indonesia, Indonesian, Indonesien, Jakarta | indonesisch
MY | Malaysia | Malaysia, Malaysian, Kuala Lumpur | malaysisch
SG | Singapur | Singapore, Singaporean, Singapur | singapurisch
AU | Australien | Australia, Australian, Australien, Canberra | australisch
NZ | Neuseeland | New Zealand, Neuseeland | neuseeländisch
"""

# Schlüssel | Anzeigename | Land (Code aus LAENDER oder leer) | Namen (Groß-/Kleinschreibung zählt)
ORGANISATIONEN = """
NATO | NATO | | NATO, Nato, North Atlantic Treaty Organization, Atlantic Alliance, Nordatlantikpakt
EU | EU | | EU, European Union, Europäische Union, Europäischen Union, European Commission, EU-Kommission, EU Commission, European Council, Europäischer Rat, European Parliament, Europaparlament, EU-Parlament, Brussels, Brüssel
UN | UN | | UN, U.N., UNO, United Nations, Vereinte Nationen, Vereinten Nationen, Security Council, Sicherheitsrat, UN-Sicherheitsrat, General Assembly, UN-Generalversammlung
G7 | G7 | | G7, G-7
G20 | G20 | | G20, G-20
BRICS | BRICS | | BRICS, Brics
OPEC | OPEC | | OPEC, Opec, OPEC+
IAEA | IAEA | | IAEA, IAEO, International Atomic Energy Agency, Internationale Atomenergiebehörde, Internationalen Atomenergiebehörde
IWF | IWF | | IMF, IWF, International Monetary Fund, Internationaler Währungsfonds, Internationale Währungsfonds, Internationalen Währungsfonds
WELTBANK | Weltbank | | World Bank, Weltbank
WTO | WTO | | WTO, World Trade Organization, Welthandelsorganisation
ISTGH | Internationaler Strafgerichtshof | | International Criminal Court, Internationaler Strafgerichtshof, Internationalen Strafgerichtshof, Internationale Strafgerichtshof, IStGH
IGH | Internationaler Gerichtshof | | International Court of Justice, ICJ, Internationaler Gerichtshof, Internationalen Gerichtshof, IGH
FED | Fed | US | Federal Reserve, Fed, FOMC, US-Notenbank, US-Zentralbank
EZB | EZB | | ECB, EZB, European Central Bank, Europäische Zentralbank, Europäischen Zentralbank
KONGRESS | US-Kongress | US | Congress, Capitol Hill, US-Kongress, House of Representatives, Repräsentantenhaus, Senate, US-Senat
SUPREME_COURT | Supreme Court | US | Supreme Court, US-Verfassungsgericht
REPUBLIKANER | Republikaner (USA) | US | Republican, GOP, Republikaner
DEMOKRATEN | Demokraten (USA) | US | Democrat, Democratic Party, Demokraten, US-Demokraten
BUNDESTAG | Bundestag | DE | Bundestag
BVERFG | Bundesverfassungsgericht | DE | Bundesverfassungsgericht
CDU_CSU | CDU/CSU | DE | CDU, CSU, Unionsfraktion, Christdemokraten
SPD | SPD | DE | SPD
AFD | AfD | DE | AfD, Alternative für Deutschland
GRUENE | Grüne | DE | Grüne, Grünen
FDP | FDP | DE | FDP
LINKE | Linke | DE | Linkspartei, Die Linke
BSW | BSW | DE | BSW, Bündnis Sahra Wagenknecht
RN | Rassemblement National | FR | Rassemblement National, National Rally
LABOUR | Labour | GB | Labour, Labour Party
TORIES | Tories | GB | Tories, Tory, Conservative Party
REFORM_UK | Reform UK | GB | Reform UK
HAMAS | Hamas | PS | Hamas
HISBOLLAH | Hisbollah | LB | Hezbollah, Hisbollah, Hizbollah
HUTHI | Huthi | YE | Houthi, Huthi, Ansar Allah
TALIBAN | Taliban | AF | Taliban
IS | IS-Miliz | | Islamic State, ISIS, ISIL, Daesh, Islamischer Staat, Islamischen Staat, IS-Miliz, IS-Terrormiliz
REVOLUTIONSGARDEN | Revolutionsgarden | IR | IRGC, Revolutionary Guard, Revolutionary Guards, Revolutionsgarde, Revolutionsgarden
IDF | IDF | IL | IDF, Israel Defense Forces, Israel Defence Forces
"""

# Schlüssel | Anzeigename | Land/Organisation | Namen (Groß-/Kleinschreibung zählt)
PERSONEN = """
trump | Donald Trump | US | Donald Trump, Trump
vance | JD Vance | US | JD Vance, J.D. Vance, Vance
rubio | Marco Rubio | US | Marco Rubio, Rubio
hegseth | Pete Hegseth | US | Pete Hegseth, Hegseth
bessent | Scott Bessent | US | Scott Bessent, Bessent
witkoff | Steve Witkoff | US | Steve Witkoff, Witkoff
musk | Elon Musk | US | Elon Musk, Musk
biden | Joe Biden | US | Joe Biden, Biden
newsom | Gavin Newsom | US | Gavin Newsom, Newsom
harris | Kamala Harris | US | Kamala Harris
ocasio_cortez | Alexandria Ocasio-Cortez | US | Alexandria Ocasio-Cortez, Ocasio-Cortez, AOC
schumer | Chuck Schumer | US | Chuck Schumer, Schumer
thune | John Thune | US | John Thune, Thune
mike_johnson | Mike Johnson | US | Mike Johnson, Speaker Johnson
jeffries | Hakeem Jeffries | US | Hakeem Jeffries, Jeffries
putin | Wladimir Putin | RU | Vladimir Putin, Wladimir Putin, Putin
lawrow | Sergej Lawrow | RU | Sergei Lavrov, Sergej Lawrow, Lavrov, Lawrow
selenskyj | Wolodymyr Selenskyj | UA | Volodymyr Zelensky, Zelensky, Zelenskyy, Selenskyj, Selenskij
xi | Xi Jinping | CN | Xi Jinping, Xi
netanjahu | Benjamin Netanjahu | IL | Benjamin Netanyahu, Netanyahu, Netanjahu
eisenkot | Gadi Eisenkot | IL | Gadi Eisenkot, Gadi Eizenkot, Eisenkot, Eizenkot
bennett | Naftali Bennett | IL | Naftali Bennett
chamenei | Ali Chamenei | IR | Ali Khamenei, Khamenei, Chamenei
peseschkian | Massud Peseschkian | IR | Masoud Pezeshkian, Pezeshkian, Peseschkian
erdogan | Recep Tayyip Erdoğan | TR | Erdogan, Erdoğan
modi | Narendra Modi | IN | Narendra Modi, Modi
kim_jong_un | Kim Jong Un | KP | Kim Jong Un, Kim Jong-un, Kim Jong-Un
merz | Friedrich Merz | DE | Friedrich Merz, Merz
klingbeil | Lars Klingbeil | DE | Lars Klingbeil, Klingbeil
weidel | Alice Weidel | DE | Alice Weidel, Weidel
soeder | Markus Söder | DE | Markus Söder, Söder
macron | Emmanuel Macron | FR | Emmanuel Macron, Macron
le_pen | Marine Le Pen | FR | Marine Le Pen, Le Pen
bardella | Jordan Bardella | FR | Jordan Bardella, Bardella
starmer | Keir Starmer | GB | Keir Starmer, Starmer
farage | Nigel Farage | GB | Nigel Farage, Farage
meloni | Giorgia Meloni | IT | Giorgia Meloni, Meloni
orban | Viktor Orbán | HU | Viktor Orbán, Viktor Orban, Orbán, Orban
magyar | Péter Magyar | HU | Péter Magyar, Peter Magyar
tusk | Donald Tusk | PL | Donald Tusk, Tusk
von_der_leyen | Ursula von der Leyen | EU | Ursula von der Leyen, von der Leyen
rutte | Mark Rutte | NATO | Mark Rutte, Rutte
guterres | António Guterres | UN | António Guterres, Antonio Guterres, Guterres
lagarde | Christine Lagarde | EZB | Christine Lagarde, Lagarde
lukaschenko | Alexander Lukaschenko | BY | Alexander Lukashenko, Lukashenko, Lukaschenko
maduro | Nicolás Maduro | VE | Nicolás Maduro, Nicolas Maduro, Maduro
machado | María Corina Machado | VE | María Corina Machado, Maria Corina Machado
milei | Javier Milei | AR | Javier Milei, Milei
lula | Lula da Silva | BR | Lula
sheinbaum | Claudia Sheinbaum | MX | Claudia Sheinbaum, Sheinbaum
carney | Mark Carney | CA | Mark Carney, Carney
takaichi | Sanae Takaichi | JP | Sanae Takaichi, Takaichi
lai_ching_te | Lai Ching-te | TW | Lai Ching-te, William Lai
bin_salman | Mohammed bin Salman | SA | Mohammed bin Salman, bin Salman, MBS
al_scharaa | Ahmed al-Scharaa | SY | Ahmed al-Sharaa, al-Sharaa, al-Scharaa
al_sisi | Abdel Fattah al-Sisi | EG | al-Sisi, el-Sisi
"""

# Wendungen, die einen Namen enthalten, aber etwas anderes meinen ("Latin America" ist nicht die USA).
# Sie werden erkannt und dann verworfen.
IGNORIEREN = """
Latin America, South America, Central America, North America, Lateinamerika, Südamerika, Mittelamerika,
Nordamerika, New Mexico, Washington Post, Washington State, Washington state, Indian Ocean, Indischer Ozean,
Indischen Ozean, Deutsche Welle, Deutsche Bank, Deutsche Bahn, Deutsche Presse-Agentur, Real Madrid,
American Airlines, Air India, Turkish Airlines, New England, France 24, Japan Times, South China Morning Post,
Kyiv Independent, Kyiv Post, Times of Israel, Moscow Times, Tehran Times, Liberal Democrats, Lib Dems,
Sweden Democrats, Social Democrats, Christian Democrats, Republican Guard
"""

# --- Themen: Schlüssel -> (Anzeigename, englische Muster, deutsche Muster) ---
THEMEN = {
    "wahlen": ("Wahlen", [
        r"elections?", r"electoral", r"votes?", r"voting", r"voters?", r"ballots?", r"polls?", r"polling",
        r"primar(?:y|ies)", r"runoffs?", r"run-offs?", r"referend\w*", r"campaign\w*", r"candidat\w*",
        r"nominees?", r"nomination\w*", r"midterms?", r"caucus\w*",
    ], [
        r"wahl", r"wahlen", r"wahlkampf\w*", r"wahlergebnis\w*", r"wahlsieg\w*", r"wähler\w*", r"stichwahl\w*",
        r"neuwahl\w*", r"präsidentschaftswahl\w*", r"bundestagswahl\w*", r"landtagswahl\w*", r"kommunalwahl\w*",
        r"parlamentswahl\w*", r"europawahl\w*", r"kongresswahl\w*", r"zwischenwahl\w*", r"vorwahl\w*",
        r"abstimmung\w*", r"volksabstimmung\w*", r"referendum\w*", r"umfrage\w*", r"kandidat\w*",
    ]),
    "konflikt": ("Krieg & Militär", [
        r"wars?", r"warfare", r"wartime", r"military", r"militar\w*", r"troops?", r"army", r"armies",
        r"soldiers?", r"air ?strikes?", r"missiles?", r"drones?", r"invasion\w*", r"invade\w*", r"offensive",
        r"front ?lines?", r"shelling", r"artillery", r"combat", r"warplanes?", r"navy", r"naval",
        r"armed forces", r"militias?", r"rebels?", r"insurgen\w*", r"ceasefire\w*", r"weapons?",
    ], [
        r"krieg\w*", r"bürgerkrieg\w*", r"militär\w*", r"truppe\w*", r"soldat\w*", r"armee\w*",
        r"streitkräfte\w*", r"bundeswehr", r"luftangriff\w*", r"rakete\w*", r"raketenangriff\w*",
        r"drohnen\w*", r"drohnenangriff\w*", r"invasion", r"offensive", r"frontlinie\w*", r"beschuss",
        r"gefecht\w*", r"kampfhandlung\w*", r"waffenlieferung\w*", r"waffen", r"miliz\w*", r"rebellen",
        r"waffenruhe", r"waffenstillstand\w*",
    ]),
    "diplomatie": ("Diplomatie", [
        r"diplomac\w*", r"diplomat\w*", r"talks", r"negotiat\w*", r"summits?", r"envoys?", r"ambassadors?",
        r"foreign ministers?", r"secretary of state", r"peace \w+", r"mediat\w*", r"treat(?:y|ies)",
        r"accords?", r"bilateral", r"multilateral", r"state visit\w*",
    ], [
        r"diplomat\w*", r"verhandl\w*", r"gespräche?", r"gipfel\w*", r"gesandte\w*", r"sondergesandte\w*",
        r"botschafter\w*", r"außenminister\w*", r"friedens\w*", r"vermittl\w*", r"abkommen", r"staatsbesuch\w*",
        r"bilateral\w*",
    ]),
    "handel": ("Sanktionen & Handel", [
        r"sanction\w*", r"tariffs?", r"trade wars?", r"trade deals?", r"trade talks", r"export controls?",
        r"embargo\w*", r"trade deficit\w*", r"trade policy", r"import duties", r"customs duties",
    ], [
        r"sanktion\w*", r"zoll", r"zölle\w*", r"strafzoll\w*", r"strafzölle\w*", r"zollstreit\w*",
        r"handelskrieg\w*", r"handelsstreit\w*", r"handelsabkommen\w*", r"handelsdeal\w*",
        r"exportkontroll\w*", r"exportverbot\w*", r"embargo\w*",
    ]),
    "regierung": ("Regierung & Parlament", [
        r"governments?", r"governing", r"cabinet", r"prime ministers?", r"presidents?", r"presidential",
        r"presidency", r"parliament\w*", r"lawmakers?", r"legislat\w*", r"congress\w*", r"senate",
        r"senators?", r"coalitions?", r"opposition", r"ministers?", r"ministry", r"chancellor\w*",
        r"administration", r"white house", r"budget\w*", r"executive orders?",
    ], [
        r"regierung\w*", r"kabinett\w*", r"koalition\w*", r"parlament\w*", r"bundestag\w*", r"bundesrat",
        r"landtag\w*", r"kanzler\w*", r"minister\w*", r"ministerium\w*", r"präsident\w*", r"opposition\w*",
        r"gesetz\w*", r"haushalt\w*", r"abgeordnete\w*", r"fraktion\w*", r"partei\w*",
    ]),
    "justiz": ("Justiz", [
        r"courts?", r"judges?", r"rulings?", r"lawsuits?", r"sued", r"sues", r"trials?", r"verdicts?",
        r"indict\w*", r"prosecut\w*", r"convict\w*", r"sentenced", r"acquit\w*", r"supreme court",
        r"appeals? court", r"attorney general", r"justice department", r"investigations?",
    ], [
        r"gericht\w*", r"urteil\w*", r"richter\w*", r"anklage\w*", r"angeklagt\w*", r"staatsanwalt\w*",
        r"prozess\w*", r"verurteil\w*", r"freispruch\w*", r"freigesprochen", r"klage\w*",
        r"verfassungsgericht\w*", r"bundesverfassungsgericht\w*", r"ermittlung\w*",
    ]),
    "proteste": ("Proteste & Unruhen", [
        r"protest\w*", r"demonstrations?", r"demonstrators?", r"riots?", r"rioting", r"unrest", r"uprisings?",
        r"crackdown\w*", r"tear gas", r"clashes",
    ], [
        r"protest\w*", r"demonstration\w*", r"demonstrant\w*", r"kundgebung\w*", r"krawall\w*", r"unruhen",
        r"aufstand\w*", r"ausschreitung\w*", r"tränengas", r"zusammenstöße\w*",
    ]),
    "atom": ("Atom & Rüstung", [
        r"nuclear", r"uranium", r"enrichment", r"warheads?", r"icbms?", r"ballistic", r"arms control",
        r"arms race", r"non-?proliferation", r"hypersonic", r"defen[cs]e spending",
    ], [
        r"atom\w*", r"nuklear\w*", r"uran", r"urananreicherung\w*", r"anreicherung\w*", r"sprengköpfe\w*",
        r"atomwaffe\w*", r"aufrüstung\w*", r"rüstung\w*", r"abrüstung\w*", r"verteidigungsausgaben",
    ]),
    "terror": ("Terror & Sicherheit", [
        r"terror\w*", r"extremis\w*", r"hostages?", r"bombings?", r"suicide bomb\w*", r"assassinat\w*",
        r"jihad\w*", r"militants?", r"gunm[ae]n", r"mass shootings?", r"hijack\w*", r"kidnap\w*",
    ], [
        r"terror\w*", r"extremis\w*", r"geisel\w*", r"anschlag\w*", r"anschläge\w*", r"attentat\w*",
        r"attentäter\w*", r"dschihad\w*", r"islamist\w*", r"sprengstoff\w*", r"entführ\w*",
    ]),
    "migration": ("Migration", [
        r"migra\w*", r"immigra\w*", r"refugees?", r"asylum", r"deport\w*",
        r"border (?:crossings?|security|wall|patrol)", r"undocumented",
    ], [
        r"migration\w*", r"migrant\w*", r"flüchtling\w*", r"geflüchtete\w*", r"asyl\w*", r"abschiebung\w*",
        r"abgeschoben", r"grenzkontroll\w*", r"zuwanderung\w*", r"einwanderung\w*",
    ]),
    "wirtschaft": ("Wirtschaft & Zentralbanken", [
        r"interest rates?", r"rate cuts?", r"rate hikes?", r"(?:cuts?|hikes?|holds?|raises?) rates",
        r"inflation\w*", r"central banks?",
        r"recession\w*", r"gdp", r"economy", r"economic", r"unemployment", r"jobs report",
        r"debt ceiling", r"treasury", r"bond yields?",
    ], [
        r"zins\w*", r"leitzins\w*", r"inflation\w*", r"notenbank\w*", r"zentralbank\w*", r"rezession\w*",
        r"konjunktur\w*", r"wirtschaft\w*", r"arbeitslos\w*", r"staatsschulden\w*", r"bip",
        r"staatsanleihe\w*",
    ]),
    "energie": ("Energie & Rohstoffe", [
        r"oil", r"crude", r"lng", r"pipelines?", r"natural gas", r"gas prices?",
        r"energy (?:crisis|prices?|supply|security)", r"rare earths?", r"critical minerals",
    ], [
        r"öl", r"ölpreis\w*", r"rohöl\w*", r"erdöl\w*", r"erdgas\w*", r"gaspreis\w*", r"flüssiggas\w*",
        r"lng", r"pipeline\w*", r"energie\w*", r"seltene erden", r"rohstoff\w*",
    ]),
    # interner Filter: Sportmeldungen aus allgemeinen Feeds aussortieren (wird nicht angezeigt)
    "_sport": ("Sport", [
        r"football", r"soccer", r"premier league", r"champions league", r"world cup", r"olympics?",
        r"olympic", r"tennis", r"golf", r"cricket", r"rugby", r"nba", r"nfl", r"mlb", r"nhl",
        r"formula (?:one|1)", r"grand prix", r"striker", r"midfielder", r"goalkeeper", r"quarterback",
        r"touchdown", r"playoffs?", r"semi-?finals?", r"coach\w*", r"matches", r"tournaments?",
        r"championships?", r"season", r"goals?", r"league",
    ], [
        r"fußball\w*", r"bundesliga\w*", r"champions league", r"weltmeister\w*", r"europameister\w*",
        r"wm", r"em", r"olympia\w*", r"olympisch\w*", r"tennis", r"golf", r"formel[ -]1", r"trainer\w*",
        r"spieltag\w*", r"torwart\w*", r"stürmer\w*", r"tor", r"tore", r"toren", r"pokal\w*", r"turnier\w*",
        r"saison\w*", r"tabelle\w*", r"dfb\w*", r"fifa", r"uefa", r"transfer\w*", r"spiel", r"spiele",
        r"liga\w*",
    ]),
}

# --- Ereignis-Signale: konkrete Vorgänge, über die Prognosemärkte typischerweise entscheiden ---
# Schlüssel -> (Anzeigename, englische Muster, deutsche Muster)
SIGNALE = {
    "waffenruhe": ("Waffenruhe", [
        r"ceasefire\w*", r"cease-fire\w*", r"truces?", r"armistice",
    ], [
        r"waffenruhe\w*", r"waffenstillstand\w*", r"feuerpause\w*",
    ]),
    "frieden": ("Friedensgespräche", [
        r"peace (?:talks?|deal|plan|agreement|process|negotiations?|summit|proposal|framework|accord|treaty|envoy)\w*",
    ], [
        r"friedensgespräch\w*", r"friedensverhandlung\w*", r"friedensplan\w*", r"friedensabkommen\w*",
        r"friedensvertrag\w*", r"friedensprozess\w*", r"friedensgipfel\w*", r"friedensinitiative\w*",
    ]),
    "angriff": ("Militärschlag", [
        r"air ?strikes?", r"air raids?", r"(?:missile|drone|rocket|military) (?:strikes?|attacks?)",
        r"bombard\w*", r"bombings?", r"shelling", r"invasion\w*", r"invade\w*", r"invading", r"incursions?",
        r"ground offensive", r"strikes? on", r"attacks? on",
    ], [
        r"luftangriff\w*", r"raketenangriff\w*", r"drohnenangriff\w*", r"angriff\w*", r"angegriffen",
        r"bombardier\w*", r"beschuss", r"beschossen", r"invasion\w*", r"einmarsch\w*", r"bodenoffensive\w*",
        r"militärschlag\w*", r"gegenangriff\w*",
    ]),
    "ruecktritt": ("Rücktritt/Sturz", [
        r"resign\w*", r"steps? down", r"stepping down", r"oust\w*", r"toppled", r"quits",
        r"forced out", r"sacked", r"fired as",
    ], [
        r"rücktritt\w*", r"zurückgetreten", r"tritt\w* zurück", r"abgesetzt", r"gestürzt", r"entmachtet",
    ]),
    "misstrauen": ("Misstrauensvotum/Amtsenthebung", [
        r"impeach\w*", r"no-confidence", r"no confidence", r"confidence vote", r"vote of confidence",
        r"censure motion",
    ], [
        r"misstrauensvotum\w*", r"misstrauensantrag\w*", r"vertrauensfrage\w*", r"amtsenthebung\w*",
    ]),
    "wahlergebnis": ("Wahlergebnis", [
        r"(?:wins?|won|winning) (?:the )?(?:\w+ )?(?:election|vote|presidency|runoff|primary|race)",
        r"elected", r"re-?elected", r"election results?", r"exit polls?", r"landslide", r"concede[sd]?",
        r"projected winner",
    ], [
        r"wahlsieg\w*", r"wahlergebnis\w*", r"gewinnt (?:die )?\w*wahl", r"gewählt", r"wiedergewählt",
        r"hochrechnung\w*", r"erdrutschsieg\w*", r"wahlniederlage\w*", r"wahlgewinner\w*",
    ]),
    "neuwahl": ("Neuwahl/Wahltermin", [
        r"snap elections?", r"early elections?", r"calls? (?:an |a )?(?:snap |early )?election",
        r"election date",
    ], [
        r"neuwahl\w*", r"vorgezogene\w* wahl\w*", r"wahltermin\w*",
    ]),
    "ernennung": ("Ernennung/Nominierung", [
        r"nominat\w*", r"appoint\w*", r"confirmed as", r"confirmation hearings?", r"sworn in",
        r"inaugurat\w*", r"named (?:as )?(?:the )?new",
    ], [
        r"ernannt", r"ernennung\w*", r"nominier\w*", r"vereidig\w*", r"amtseinführung\w*", r"designiert\w*",
        r"amtsantritt",
    ]),
    "sanktionen": ("Sanktionen", [r"sanction\w*"], [r"sanktion\w*"]),
    "zoelle": ("Zölle", [
        r"tariffs?", r"import dut(?:y|ies)", r"customs dut(?:y|ies)", r"trade wars?",
    ], [
        r"zoll", r"zölle\w*", r"strafzoll\w*", r"strafzölle\w*", r"zollstreit\w*", r"zollpaket\w*",
        r"handelskrieg\w*",
    ]),
    "zinsen": ("Zinsentscheid", [
        r"rate cuts?", r"rate hikes?", r"(?:cuts?|raises?|hikes?|holds?) (?:interest )?rates",
        r"interest rate decisions?", r"fomc", r"basis points?", r"bps",
    ], [
        r"zinssenkung\w*", r"zinserhöhung\w*", r"leitzins\w*", r"zinsentscheid\w*", r"zinswende",
        r"basispunkt\w*", r"(?:senkt|erhöht) (?:den )?(?:leit)?zins\w*",
    ]),
    "gipfel": ("Gipfel/Treffen", [
        r"summits?", r"meets? with", r"met with", r"meeting with", r"talks with", r"state visit\w*",
        r"phone call with", r"call with",
    ], [
        r"gipfel\w*", r"gipfeltreffen\w*", r"staatsbesuch\w*", r"telefonat\w*", r"trifft",
        r"treffen sich", r"spitzentreffen\w*", r"krisentreffen\w*",
    ]),
    "abkommen": ("Abkommen/Einigung", [
        r"agreements?", r"treat(?:y|ies)", r"accords?", r"pacts?", r"breakthrough",
        r"(?:reach|strike|struck|sign|clinch|seal|agree)\w* (?:on )?(?:a |an |the )?(?:\w+ )?(?:deal|agreement|pact)",
    ], [
        r"abkommen\w*", r"einigung\w*", r"einigen sich", r"geeinigt", r"vertrag", r"verträge",
        r"vereinbarung\w*", r"durchbruch",
    ]),
    "urteil": ("Anklage/Urteil", [
        r"indict\w*", r"charged with", r"convicted", r"sentenced", r"acquitted", r"verdicts?", r"guilty",
        r"(?:court|judge|justices?) rul\w*", r"struck down", r"overturn\w*",
        r"blocked by (?:a )?(?:federal )?judge",
    ], [
        r"angeklagt", r"anklage\w*", r"verurteilt", r"freigesprochen", r"urteil\w*", r"schuldig", r"kippt",
    ]),
    "festnahme": ("Festnahme", [
        r"arrest\w*", r"detained", r"detain\w*", r"custody", r"extradit\w*",
    ], [
        r"festgenommen", r"festnahme\w*", r"verhaftet", r"verhaftung\w*", r"haftbefehl\w*", r"ausgeliefert",
        r"auslieferung\w*",
    ]),
    "tote": ("Tote/Tötung", [
        r"killed", r"kills?", r"killings?", r"dead", r"deaths?", r"death toll", r"dies", r"died",
        r"assassinat\w*", r"casualt\w*", r"fatalit\w*",
    ], [
        r"getötet", r"tote", r"toten", r"todesopfer\w*", r"stirbt", r"gestorben", r"ermordet", r"tötung\w*",
        r"attentat\w*", r"ums leben",
    ]),
    "putsch": ("Putsch", [
        r"coups?", r"coup d'état", r"coup attempt", r"putsch\w*", r"seiz\w* power",
    ], [
        r"putsch\w*", r"staatsstreich\w*", r"umsturz\w*", r"macht ergriffen", r"machtergreifung\w*",
    ]),
    "atomprogramm": ("Atomprogramm", [
        r"nuclear (?:tests?|deal|talks|program(?:me)?s?|sites?|facilit\w*|weapons?|enrichment|warheads?|arsenal)",
        r"enrichment", r"enriched uranium", r"uranium",
    ], [
        r"atomtest\w*", r"atomprogramm\w*", r"atomabkommen\w*", r"atomgespräch\w*", r"atomwaffe\w*",
        r"atomanlage\w*", r"urananreicherung\w*", r"angereichert\w* uran\w*",
    ]),
    "proteste": ("Proteste", [
        r"protest\w*", r"demonstrations?", r"demonstrators?", r"riots?", r"rioting", r"unrest",
        r"uprisings?", r"crackdown\w*", r"tear gas",
    ], [
        r"protest\w*", r"demonstration\w*", r"demonstrant\w*", r"kundgebung\w*", r"krawall\w*", r"unruhen",
        r"aufstand\w*", r"ausschreitung\w*", r"tränengas",
    ]),
    "shutdown": ("Shutdown/Haushaltsstreit", [
        r"shutdowns?", r"debt ceiling", r"debt limit", r"government funding", r"stopgap",
        r"continuing resolution", r"funding bill",
    ], [
        r"shutdown\w*", r"haushaltssperre\w*", r"schuldenobergrenze\w*", r"schuldengrenze\w*",
        r"haushaltsstreit\w*", r"übergangshaushalt\w*",
    ]),
    "referendum": ("Referendum", [
        r"referend\w*", r"plebiscites?",
    ], [
        r"referendum\w*", r"volksabstimmung\w*", r"volksentscheid\w*", r"volksbefragung\w*",
    ]),
    "geiseln": ("Geiseln/Gefangene", [
        r"hostages?", r"prisoner (?:swap|exchange)s?", r"captives?",
    ], [
        r"geisel\w*", r"gefangenenaustausch\w*",
    ]),
    "blockade": ("Blockade/Seewege", [
        r"blockades?", r"naval blockade", r"strait of hormuz", r"hormuz", r"red sea", r"shipping lanes?",
    ], [
        r"blockade\w*", r"seeblockade\w*", r"straße von hormus", r"hormus", r"rote\w* meer\w*",
    ]),
}

# --- Eskalation: Wörter, die auf Zuspitzung bzw. Entspannung hindeuten (Index -1 … +1) ---
ESKALATION = {
    "en": [
        r"escalat\w*", r"threat\w*", r"warns?", r"warned", r"warnings?", r"retaliat\w*", r"mobili[sz]\w*",
        r"ultimatums?", r"provocat\w*", r"air ?strikes?", r"invasion\w*", r"invade\w*", r"offensive",
        r"attack\w*", r"bombard\w*", r"shelling", r"missiles?", r"deploy\w*", r"tensions?", r"clash\w*",
        r"hostil\w*", r"sanction\w*",
    ],
    "de": [
        r"eskal\w*", r"droh(?:t|en|ung\w*|end\w*|te\w*)", r"warn\w*", r"vergeltung\w*", r"mobilmach\w*",
        r"ultimatum\w*", r"provokation\w*", r"provozier\w*", r"luftangriff\w*", r"angriff\w*", r"invasion\w*",
        r"offensive\w*", r"beschuss", r"rakete\w*", r"spannung\w*", r"zusammenstöße\w*", r"sanktion\w*",
    ],
}
DEESKALATION = {
    "en": [
        r"de-?escalat\w*", r"ceasefire\w*", r"cease-fire\w*", r"truces?", r"peace\w*", r"talks",
        r"negotiat\w*", r"agreements?", r"deals?", r"withdraw\w*", r"pull ?back", r"diplomac\w*",
        r"dialogue", r"reconcil\w*", r"eas(?:e|es|ed|ing)", r"lift\w* sanctions", r"prisoner (?:swap|exchange)\w*",
        r"releas\w* (?:of )?hostages?", r"hostages? releas\w*",
    ],
    "de": [
        r"deeskal\w*", r"waffenruhe\w*", r"waffenstillstand\w*", r"feuerpause\w*", r"frieden\w*",
        r"verhandl\w*", r"gespräch\w*", r"abkommen\w*", r"einigung\w*", r"rückzug\w*", r"abzug\w*",
        r"diplomat\w*", r"dialog\w*", r"entspannung\w*", r"annäherung\w*", r"gefangenenaustausch\w*",
        r"freilassung\w*", r"lockerung\w*",
    ],
}

# Wörter ohne Aussagekraft (für Story-Gruppierung und Polymarket-Abgleich)
STOPPWOERTER = set("""
the a an and or of to in on for with at by from as is are was were be been being this that these those it its
into over after amid about than more most new says say said could would will may might can just now how why
what who whom when where here there their they them you your our we his her him she he not no yes vs via up
down out off per has have had do does did done get gets got also says amid while during before through
until since against between under again further once only own same so too very s t one two three first
last next year years week weeks day days today yesterday tomorrow time report reports update live latest
news video watch analysis opinion explainer interview inside behind make makes made take takes took
amp mr ms dr like want wants need needs back still even much many any all some other another such
end ends ending by before after through within least least big
january february march april may june july august september october november december
der die das den dem des und oder ein eine einen einem einer eines ist sind war waren wird werden wurde
wurden mit von für auf im in zu zum zur bei nach aus über unter wie was wer warum jetzt heute gestern morgen
neue neuer neues neuen sich nicht auch noch nur schon mehr als an am um es er sie wir ihr ihre ihren sein
seine seinen hat haben hatte hatten kann können soll sollen will wollen muss müssen dass daß doch aber
beim vom bis seit gegen ohne durch so wenn weil damit dabei sowie laut sagt sagte live ticker liveticker
newsblog kommentar analyse video januar februar märz april mai juni juli august september oktober november
dezember
""".split())
