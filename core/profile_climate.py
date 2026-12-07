"""Climate-tech search profile (SCOUT_DOMAIN=climate).

Climate language is used loosely in grant abstracts ("sustainable", "net zero",
"climate", "circular economy" appear on everything from battery chemistry to
tourism strategy), so this profile is deliberately stricter than the medtech one:

  * platform_terms          physical technologies that are climate-relevant on their own
  * guarded_platform_terms  ambiguous words ("battery", "membrane", "hydrogen", "ammonia")
                            that only count when a physical-energy context phrase is also present
  * application_terms       the "why it matters" words, split into firm and loose (loose_terms);
                            a match resting on loose words alone is demoted, and dropped outright
                            when the text also uses greenwashing-style wording (veneer_patterns)
  * extra_academic_markers  sector research institutes, councils and trusts that must not earn the
    / research_bodies           company bonus or anchor a cluster (research_bodies is the word-bounded
    non_venture_name_patterns   list for acronyms; the patterns catch advisory and offsetting firms)
  * extra_large_corporates  utilities, oil and gas, OEMs and agri majors that show up in consortia
  * subsectors              report grouping (storage, hydrogen, carbon capture, agritech, grid, ...)

Matching is word-bounded (see core.domain) so "grid" does not hit "gridded" and "tno" does not
hit "Antonov". Hyphens and spaces are interchangeable in terms ("net zero" == "net-zero").
"""

from __future__ import annotations

CLIMATE_PROFILE: dict = {
    "label": "climate tech (storage, hydrogen, carbon capture, agritech, grid, heat, solar, wind, fuels)",
    "title": "Climate Venture Scout",
    "word_boundaries": True,
    # ------------------------------------------------------------------ terms
    "platform_terms": [
        # storage
        "solid-state battery", "sodium-ion", "lithium-ion", "lithium-sulfur", "lithium-sulphur",
        "flow battery", "redox flow", "supercapacitor", "thermal energy storage", "thermal storage",
        "thermal battery", "pumped hydro", "compressed air energy storage",
        "liquid air energy storage", "gravity energy storage", "phase change material",
        "battery recycling", "battery second life", "lithium recovery",
        # hydrogen
        "electrolyser", "electrolyzer", "fuel cell", "green hydrogen", "hydrogen production",
        "hydrogen storage", "water electrolysis", "water splitting", "proton exchange membrane",
        "green ammonia", "ammonia cracking", "hydrogen fuel",
        # carbon capture and removal
        "direct air capture", "carbon capture", "carbon dioxide removal", "biochar",
        "enhanced weathering", "carbon mineralisation", "carbon mineralization", "co2 capture",
        "carbon utilisation", "carbon utilization", "beccs", "ccus",
        # grid
        "smart grid", "microgrid", "vehicle-to-grid", "demand side response", "demand response",
        "virtual power plant", "grid flexibility", "grid balancing", "grid stability", "hvdc",
        "electric vehicle charging", "ev charging", "smart meter",
        # solar, heat, wind and marine
        "perovskite solar", "solar cell", "photovoltaic", "tandem solar", "solar panel",
        "solar module", "agrivoltaic", "heat pump", "geothermal", "waste heat", "district heating",
        "heat network", "wind turbine", "wind farm", "wind energy", "wind power", "offshore wind", "floating wind", "tidal energy",
        "tidal stream", "tidal turbine", "wave energy", "marine energy",
        # fuels and circular
        "sustainable aviation fuel", "e-fuel", "synthetic fuel", "biofuel", "biogas", "biomethane",
        "anaerobic digestion", "chemical recycling",
        # agritech
        "precision agriculture", "precision farming", "precision horticulture", "smart farming",
        "digital agriculture", "vertical farming", "indoor farming", "controlled environment agriculture",
        "hydroponic", "aeroponic", "agricultural robot", "agricultural robotics", "agri-robot",
        "crop monitoring", "crop phenotyping", "livestock monitoring", "enteric methane",
        "regenerative agriculture", "biostimulant", "biopesticide", "biofertiliser", "biofertilizer",
        "alternative protein", "precision fermentation", "cultivated meat", "cellular agriculture",
        "nitrogen use efficiency", "soil carbon", "soil sensing", "agritech", "agri-tech",
    ],
    # Ambiguous words: counted only when the context regex also matches somewhere in the text.
    "guarded_platform_terms": {
        "battery": r"cathode|anode|electrode|electrolyte|lithium|sodium|energy density|energy storage|"
                   r"electric vehicle|\bevs?\b|charging|cell chemistry|state of (charge|health)|gigafactor|"
                   r"electrification|zero.emission|e.mobility|"
                   r"battery[- ](electric|powered|assisted|pack|cell|system|management|manufactur\w*|material|"
                   r"technolog\w*|storage|life|degradation|swap\w*|chemistr\w*|waste|recycl\w*|supply|"
                   r"second.life|strategy|energy)",
        "batteries": r"cathode|anode|electrode|electrolyte|lithium|sodium|energy density|energy storage|"
                     r"electric vehicle|\bevs?\b|charging|cell chemistry|state of (charge|health)|gigafactor|"
                     r"electrification|zero.emission|"
                     r"batter(y|ies) (waste|recycl\w*|supply|second.life|manufactur\w*)",
        "membrane": r"fuel cell|electrolys|carbon capture|co2|carbon dioxide|hydrogen|gas separation|"
                    r"proton exchange|ion exchange|desalination|flow battery|redox flow",
        "ammonia": r"green ammonia|ammonia (fuel|cracking|synthesis|production|combustion|engine)|haber|"
                   r"hydrogen carrier|carbon.free|zero.carbon|\bnh3\b|(hydrogen|fertili[sz]er|decarboni[sz]\w*).{0,60}ammonia|"
                   r"ammonia.{0,60}(hydrogen|decarboni[sz]\w*|fertili[sz]er|net.?zero|fuel|engine|marine|ship\w*|energy)|"
                   r"(fuel|engine|marine|ship\w*|energy).{0,40}ammonia",
        "electrolysis": r"hydrogen|water (electrolysis|splitting)|green|co2|carbon dioxide|alkaline|"
                        r"\bpem\b|proton exchange|renewable",
        "power electronics": r"grid|inverter|converter|renewable|electric vehicle|wide.?bandgap|silicon carbide|"
                             r"\bsic\b|\bgan\b|charging|energy storage|motor drive",
        "perovskite": r"solar|photovoltaic|\bpv\b|tandem|energy harvesting",
        "hydrogen": r"fuel|decarboni[sz]\w*|zero.carbon|net.?zero|propulsion|combustion|vehicles?|aircraft|aviation|"
                    r"emissions?|electroly\w*|renewable|hydrogen (storage|production|economy|supply|systems?|network|"
                    r"infrastructure|refuel\w*|turbine|boiler|heating|blend\w*|pumps?)|(storage|production|supply) of hydrogen|"
                    r"liquid hydrogen|(green|blue|low.carbon|clean) hydrogen",
        "fertiliser": r"low.carbon|green|emissions|nitrogen use|slow.release|decarboni[sz]\w*|net.?zero|ammonia|"
                      r"nitrous oxide|biofertili[sz]er|"
                      r"precision|sensing|sensors?|variable.rate|nitrogen losses|nutrient (sensing|management)",
        "fertilizer": r"low.carbon|green|emissions|nitrogen use|slow.release|decarboni[sz]\w*|net.?zero|ammonia|"
                      r"nitrous oxide|biofertili[sz]er|"
                      r"precision|sensing|sensors?|variable.rate|nitrogen losses|nutrient (sensing|management)",
        "methane": r"livestock|cattle|ruminant|enteric|dairy|rumen|landfill|leak|flaring|abatement|venting|"
                   r"emissions reduction|detection|monitoring|satellite|oil and gas|sheep",
    },
    # Firm application terms: substantive reasons a technology matters for emissions or energy.
    "application_terms": [
        "decarbonisation", "decarbonization", "emissions reduction", "reduce emissions",
        "reducing emissions", "greenhouse gas", "carbon removal", "energy storage",
        "energy efficiency", "energy transition", "renewable energy", "clean energy",
        "electrification", "zero emission", "fossil fuel", "carbon intensity", "low carbon",
        "food security", "resource efficiency", "water use efficiency",
        "zero carbon", "carbon free", "critical raw material", "critical metal",
        "energy security", "energy system", "clean fuel",
        # loose application terms (see loose_terms)
        "net zero", "sustainable", "sustainability", "climate", "circular economy", "recycling",
        "carbon neutral", "renewable", "grid",
    ],
    # The "climate language is used loosely" list: boilerplate that appears on grants of every kind.
    "loose_terms": [
        "net zero", "sustainable", "sustainability", "climate", "circular economy", "recycling",
        "carbon neutral", "renewable", "grid",
    ],
    "strong_terms": [
        "direct air capture", "green hydrogen", "solid-state battery", "sodium-ion",
        "long duration energy storage", "long-duration energy storage",
        "carbon dioxide removal", "sustainable aviation fuel", "grid-scale storage",
        "grid scale storage", "heat pump", "enhanced weathering", "electrolyser", "electrolyzer",
        "flow battery", "perovskite solar", "precision agriculture", "vertical farming",
        "controlled environment agriculture", "enteric methane", "smart grid", "biochar",
        "thermal energy storage", "vehicle-to-grid", "demand side response",
        "agricultural robotics", "precision fermentation", "carbon capture",
    ],
    "gtr_search_terms": [
        # storage
        "solid-state battery", "sodium-ion battery", "long duration energy storage",
        "grid-scale storage", "thermal energy storage", "battery recycling", "flow battery",
        # hydrogen
        "green hydrogen electrolyser", "fuel cell", "green ammonia",
        # carbon capture and removal
        "direct air capture", "carbon dioxide removal", "carbon capture and storage",
        "enhanced weathering", "biochar",
        # grid
        "smart grid", "demand side response", "vehicle-to-grid", "power electronics converter",
        # heat, solar, fuels
        "heat pump decarbonisation", "perovskite solar", "sustainable aviation fuel", "geothermal",
        # agritech
        "precision agriculture", "vertical farming", "agricultural robotics", "soil carbon",
        "enteric methane", "alternative protein",
    ],
    "priority_funders": {"EPSRC", "Innovate UK", "NERC", "BBSRC", "STFC"},
    # ----------------------------------------------------- greenwashing-style filters
    # Wording typical of a project that is about reporting, finance, behaviour or messaging rather
    # than hardware. A match that rests on loose climate language alone AND hits one of these is
    # dropped; a match with firm technical evidence is kept but takes a score penalty.
    "veneer_patterns": {
        "social-science framing": (
            r"climate (anxiety|grief|communication|justice|activis\w*|denial|scepticism|skepticism|migration|"
            r"litigation|psycholog\w*|attitudes?|narratives?|discourse|education|literacy|governance)|"
            r"public (perception|attitudes?|engagement|awareness)|behaviou?r(al)? change|"
            r"citizens?'? assembl\w*|stakeholder engagement"
        ),
        "ESG / finance / offsets": (
            r"\besg\b|green (finance|bonds?|investment|washing)|sustainable (finance|investment)|"
            r"impact invest\w*|carbon (credits?|offsets?|offsetting|trading|markets?|pricing|accounting)|"
            r"scope [123] emissions|climate (risk|disclosure|reporting)|"
            r"sustainability (reporting|report|strategy|consult\w*|standards?|rating|metrics|assessment|audit)"
        ),
        "corporate / marketing wording": (
            r"(corporate|business|company|organi[sz]ation|sme)s?'? net.?zero (strategy|roadmap|plan|transition)|"
            r"net.?zero (toolkit|pledge|commitment)|corporate social responsib\w*|\bcsr\b|"
            r"supply chain (sustainability|transparency|due diligence)|circular business models?|"
            r"sustainable (tourism|fashion|procurement|consumption|lifestyle|business)|"
            r"green (marketing|consumer|brand\w*|skills|jobs)|eco.?label\w*|"
            r"carbon footprint(ing)? (calculator|tool|reporting|assessment|labell?ing)"
        ),
        "plans and strategies (policy, not technology)": (
            r"(local|regional|industrial|cluster)[\w\s]{0,30}decarboni[sz]ation (plan|strategy|roadmap|pathway)|"
            r"decarboni[sz]ation (plan|strategy|roadmap)s? for"
        ),
    },
    # A veneer label that always costs points, even on a strong technical match (policy and plans are
    # not technology). Any other label only costs points when the match is not backed by a STRONG
    # term, or when two or more labels hit together.
    "veneer_decisive_labels": ["plans and strategies (policy, not technology)"],
    # Clustered ventures whose Companies House record is this old are dropped from the cluster
    # section: a 20-35 year old subsidiary or farm repeating on consortium grants is not an early venture.
    "venture_max_age_years": 15,
    # Each sub-sector with candidates gets at least this many report slots, taken from the candidate
    # pool, so hydrogen and storage cannot crowd out grid, solar, heat and wind.
    "subsector_min_in_report": 6,
    "title_stoplist": [r"\bPFAS\b"],
    # ------------------------------------------------------------ organisation stoplists
    # Never a "company" for the company bonus or cluster anchoring. Long, distinctive names go in
    # extra_academic_markers (case-insensitive substrings, the shared profile convention). Short
    # acronyms and everyday words go in research_bodies, which is word-bounded, because as plain
    # substrings "cea" would hit "ocean" and "council" would hit "councillor".
    "extra_academic_markers": [
        "rothamsted", "john innes", "james hutton", "harper adams", "faraday institution",
        "energy systems catapult", "carbon trust", "energy saving trust", "natural resources institute",
        "uk centre for ecology", "british geological survey", "met office", "atomic energy authority",
        "national nuclear laboratory", "plymouth marine laboratory", "royal botanic gardens",
        "wageningen research", "ifp energies nouvelles", "joint research centre", "european commission",
        "combined authority", "local authority", "greater london authority", "department for",
        "science and technology facilities", "diamond light source", "facilities council",
        "tuv sud", "tuv nord", "european marine energy centre", "manufacturing technology centre",
        "agri-tech centre", "international lead association", "housing association",
    ],
    "research_bodies": [
        "NIAB", "SRUC", "ADAS", "AHDB", "CABI", "UKAEA", "TNO", "SINTEF", "DLR", "ENEA", "CEA",
        "IFPEN", "ZSW", "TECNALIA", "IMDEA", "CIEMAT", "VITO", "ECN", "NREL", "COUNCIL",
    ],
    # Names that signal advisory, certification or reporting businesses, not technology ventures.
    "non_venture_name_patterns": [
        r"\bCONSULT(ING|ANCY|ANTS?)\b", r"\bADVISOR(Y|S)\b", r"\bESG\b", r"\bOFFSETS?\b",
        r"\bCARBON (CREDITS?|TRADING|MARKETS?|ACCOUNTING)\b", r"\bSUSTAINABILITY (SERVICES|SOLUTIONS)\b",
        r"\bCERTIFICATION\b", r"\bACCREDITATION\b", r"\bASSURANCE\b", r"\bTRAINING\b", r"\bSKILLS\b",
    ],
    "extra_large_corporates": [
        "SHELL", "BP", "EDF", "ORSTED", "VATTENFALL", "RWE", "E.ON", "IBERDROLA", "ENGIE", "ENEL",
        "TOTALENERGIES", "TOTAL ENERGIES", "EQUINOR", "CHEVRON", "EXXON", "EXXONMOBIL", "SSE",
        "SCOTTISHPOWER", "SCOTTISH POWER", "CENTRICA", "NATIONAL GRID", "UK POWER NETWORKS",
        "WESTERN POWER DISTRIBUTION", "NORTHERN POWERGRID", "ELECTRICITY NORTH WEST", "SP ENERGY NETWORKS",
        "SOUTHERN GAS NETWORKS", "CADENT", "VESTAS", "GE VERNOVA", "GENERAL ELECTRIC", "ROLLS-ROYCE",
        "ROLLS ROYCE", "JOHNSON MATTHEY", "TOYOTA", "NISSAN", "HONDA", "JAGUAR LAND ROVER", "TATA",
        "AIRBUS", "BOEING", "SAFRAN", "BAE SYSTEMS", "ABB", "SCHNEIDER ELECTRIC", "HITACHI",
        "MITSUBISHI", "LG ENERGY", "SAMSUNG", "PANASONIC", "CATL", "BASF", "SYNGENTA", "CORTEVA",
        "JOHN DEERE", "CNH", "SNAM", "HORIBA", "INDUSTRIE DE NORA", "WALES & WEST UTILITIES", "EXOLUM",
        "SOUTHERN ELECTRIC", "WSP", "DFDS", "PHOTOCENTRIC", "E.ON", "EON UK", "STAR REFRIGERATION", "LUCIDEON",
        "FORTH PORTS", "ASSOCIATED BRITISH PORTS", "BABCOCK", "AMERESCO", "CEFETRA", "SEVERN TRENT", "UNITED UTILITIES", "THAMES WATER", "ANGLIAN WATER", "KUBOTA", "NESTLE", "UNILEVER", "TESCO", "SAINSBURY", "COCA-COLA",
        "PEPSICO", "CARGILL", "YARA", "NUTRIEN", "DANONE", "BUNGE", "LINDE", "AIR LIQUIDE", "AIR PRODUCTS",
    ],
    # --------------------------------------------------------------- report sub-sectors
    # Ordered; the first five are the core sub-sectors, the rest are shown when present.
    # Each term is a regex, word-bounded and case-insensitive. The best distinct-hit count wins;
    # ties go to the earlier entry. Signals with no hit land in "other".
    "subsectors": {
        "storage": {
            "label": "Energy storage",
            "terms": [
                r"batter(y|ies)", r"solid.state", r"sodium.ion", r"lithium", r"flow batter\w+", r"redox flow",
                r"supercapacitor", r"(thermal|energy) storage", r"long.duration energy", r"pumped hydro",
                r"compressed air", r"liquid air", r"gravity (energy )?storage", r"cathode", r"anode",
                r"electrolyte", r"phase change material", r"thermal batter\w+", r"grid.scale storage",
            ],
        },
        "hydrogen": {
            "label": "Hydrogen",
            "terms": [
                r"hydrogen", r"electroly[sz]\w+", r"fuel cell", r"green ammonia", r"ammonia cracking",
                r"proton exchange", r"water splitting",
            ],
        },
        "carbon_capture": {
            "label": "Carbon capture and removal",
            "terms": [
                r"direct air capture", r"carbon (capture|dioxide removal|removal|mineralis\w+|mineraliz\w+|"
                r"utilis\w+|utiliz\w+)", r"co2 capture", r"(carbon|co2|pollution)\W+(\w+\W+){0,3}capture", r"biochar", r"enhanced weathering", r"beccs",
                r"ccus", r"sorbent", r"negative emissions",
            ],
        },
        "agritech": {
            "label": "Agritech",
            "terms": [
                r"agricultur\w*", r"agri.?tech", r"farming", r"farmers?", r"on.farm", r"farm (emissions|management|robot\w*)", r"crops?", r"livestock", r"soil", r"fertili[sz]er",
                r"hydroponic", r"aeroponic", r"horticultur\w*", r"biostimulant", r"biopesticide",
                r"enteric", r"alternative protein", r"precision fermentation", r"cultivated meat",
                r"agrivoltaic", r"vertical farm\w*", r"nitrogen use",
            ],
        },
        "grid": {
            "label": "Grid and power systems",
            "terms": [
                r"smart grid", r"micro.?grid", r"power grid", r"electricity (grid|network)",
                r"vehicle.to.grid", r"demand (side )?response", r"virtual power plant", r"grid (flexibility|balancing|stability|inertia)",
                r"hvdc", r"power electronics", r"inverter", r"(ev|electric vehicle) charging", r"smart meter",
                r"distribution network", r"transmission network",
            ],
        },
        "solar": {
            "label": "Solar",
            "terms": [r"solar", r"photovoltaic", r"perovskite", r"\bpv\b"],
        },
        "heat": {
            "label": "Heat and geothermal",
            "terms": [r"heat pump", r"geothermal", r"waste heat", r"district heating", r"heat network"],
        },
        "wind_marine": {
            "label": "Wind and marine energy",
            "terms": [r"wind (turbine|farm|energy|power)", r"offshore wind", r"floating wind", r"tidal", r"wave energy",
                      r"marine energy"],
        },
        "fuels": {
            "label": "Sustainable fuels and bioenergy",
            "terms": [r"sustainable aviation fuel", r"e.fuel", r"synthetic fuel", r"biofuel\w*", r"biogas",
                      r"biomethane", r"anaerobic digestion"],
        },
        "circular": {
            "label": "Circular economy and recycling",
            "weight": 0.5,   # generic: should only win when nothing more specific hits
            "terms": [r"recycl\w+", r"chemical recycling", r"lithium recovery", r"second life"],
        },
    },
    "other_subsector_label": "Other climate",
}
