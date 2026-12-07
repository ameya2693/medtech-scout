"""Domain definitions (search profiles) for the venture scout.

Select a profile with the SCOUT_DOMAIN environment variable:
    SCOUT_DOMAIN=medtech   (default)  diagnostics / IVD / microfluidics (+ organ-on-chip, therapeutics-adjacent)
    SCOUT_DOMAIN=climate              climate tech: storage, hydrogen, carbon capture, agritech, grid,
                                      heat, solar, wind, fuels (profile in core/profile_climate.py)
    SCOUT_DOMAIN=semis                semiconductors / photonics: compound semis (SiC, GaN), silicon
                                      photonics / PICs, chip design (RISC-V), MEMS, power electronics,
                                      packaging, neuromorphic, 2D materials

    SCOUT_DOMAIN=quantum              quantum computing, sensing, timing, communications, enabling hardware
    SCOUT_DOMAIN=ai                   applied AI in deep tech (UK, EU, India); adds OpenAlex papers, GitHub orgs
                                      and Hugging Face corroboration (see sources/openalex.py etc.)
    SCOUT_DOMAIN=robotics             robotics: manipulation, mobile/legged, surgical, agri, inspection,
                                      exoskeletons (word-bounded, guarded terms, farm end-users excluded)

A profile may also carry optional keys:
    title                    report heading
    extra_academic_markers   sector research / catapult / network bodies (never treated as companies)
    extra_large_corporates   sector incumbents (no company bonus, never anchor a cluster)
    cpc_classes              CPC classes for the (not yet built) patent phase
    ip_categories            technology areas used to flag findings for the patent phase
    weak_terms               generic terms that pass the domain gate but earn no topic points
                             (when set, application terms are weak too)
    org_stoplist             exact normalised names that never anchor a cluster or lead
    title_stoplist           regexes; GtR/CORDIS projects whose TITLE matches are dropped
    gtr_max_pages            GtR pages (x25 records) per search term, default 8
    company_led_list         True -> also write the full list of company-led projects
    max_projects_per_venture cluster size above which a company is treated as a hub, default 12

A profile with "word_boundaries": True (climate) matches word-bounded instead, and may also carry:
    guarded_platform_terms   {ambiguous term: context regex}; counts only if the context also appears
    loose_terms              boilerplate application words ("sustainable", "net zero"): earn no topic
                             points, a loose-only match is demoted, and is dropped if it also carries
                             veneer_patterns wording (ESG, offsets, marketing)
    veneer_patterns          {label: regex} greenwashing-style wording
    research_bodies          word-bounded names/acronyms that are never companies
    non_venture_name_patterns  regexes for advisory/offsetting businesses that are never companies
    subsectors               ordered report grouping (see core/subsector.py)

Note: matching is substring-based (no word boundaries) unless a profile opts in as above, so short
acronyms such as
"GaN", "SiC", "InP" or "ASIC" must only appear inside longer phrases, otherwise
they fire on "organ", "basic", "input" and so on.

Everything else (company detection, grant-track classification, scoring,
clustering) is domain-independent.
"""

from __future__ import annotations

import os
import re

from core.profile_climate import CLIMATE_PROFILE

PROFILES: dict[str, dict] = {
    "medtech": {
        "label": "diagnostics / IVD / microfluidics",
        "platform_terms": [
            "microfluidic", "lab-on-chip", "lab on a chip", "lab-on-a-chip",
            "lateral flow", "point-of-care", "point of care", "poct",
            "biosensor", "immunoassay", "lateral-flow", "organ-on-chip",
            "organ-on-a-chip", "microphysiological", "paper-based assay",
            "digital pcr", "isothermal amplification", "loop-mediated",
            "lamp assay", "microarray", "electrochemical sensor",
            "surface plasmon resonance", "nanopore", "droplet microfluidic",
            "crispr", "wearable biosensor", "cell-free",
            # cartridge implies a microfluidic / lab-on-chip consumable
            "in vitro cartridge", "diagnostic cartridge", "test cartridge",
            "assay cartridge", "microfluidic cartridge", "cartridge-based",
        ],
        "application_terms": [
            "diagnostic", "diagnosis", "in vitro diagnostic", "ivd",
            "molecular diagnostic", "infectious disease", "biomarker",
            "liquid biopsy", "early detection", "screening test", "assay",
            "pathogen detection", "companion diagnostic", "self-test",
            "rapid test", "antigen test", "antibody test", "sepsis",
            "antimicrobial resistance", "amr",
            "therapeutic", "drug discovery", "drug screening", "drug delivery",
            # home / consumer diagnostics
            "hormone monitoring", "in-home monitoring", "at-home test",
            "home testing", "saliva test", "women's health",
        ],
        "strong_terms": [
            "microfluidic diagnostic", "lab-on-chip diagnostic",
            "point-of-care diagnostic", "in vitro diagnostic device",
            "digital pcr", "lateral flow assay", "organ-on-chip",
            "organ-on-a-chip", "microphysiological system",
        ],
        "gtr_search_terms": [
            "microfluidic diagnostic", "point-of-care diagnostic", "lab-on-chip",
            "in vitro diagnostic", "biosensor diagnostic", "lateral flow assay",
            # expansion
            "lab-on-a-chip", "organ-on-chip", "microphysiological system",
            "CRISPR diagnostic", "isothermal amplification", "digital PCR",
            "wearable biosensor", "sepsis diagnostic",
            "antimicrobial resistance diagnostic", "drug delivery microfluidic",
            # home / consumer diagnostics and cartridges
            "in-home monitoring", "at-home test", "home testing", "hormone monitoring",
            "saliva test", "women's health diagnostic", "in vitro cartridge",
            "diagnostic cartridge", "microfluidic cartridge",
        ],
        "priority_funders": {"MRC", "EPSRC", "Innovate UK", "BBSRC", "NIHR"},
    },
    "climate": CLIMATE_PROFILE,
    "semis": {
        "label": "semiconductors / photonics (compound semis, silicon photonics, chip design, MEMS, power electronics, packaging)",
        "title": "Semiconductor & Photonics Venture Scout",
        "platform_terms": [
            # compound / wide-bandgap
            "compound semiconductor", "silicon carbide", "4h-sic", "sic mosfet", "sic power",
            "sic device", "sic wafer", "sic substrate", "gallium nitride", "gan-on-si",
            "gan-on-silicon", "gan hemt", "gan transistor", "gan power", "gan-based", "gan device",
            "gallium oxide", "ga2o3", "indium phosphide", "gallium arsenide", "wide bandgap",
            "wide-bandgap", "ultra-wide bandgap", "power semiconductor", "power device",
            "power electronics", "power module",
            # photonics
            "silicon photonics", "photonic integrated circuit", "integrated photonics",
            "photonic chip", "photonic integrated", "silicon nitride waveguide", "lithium niobate",
            "co-packaged optics", "optical transceiver", "vcsel", "laser diode",
            "semiconductor laser", "quantum dot laser", "micro-led", "microled", "photodetector",
            "single-photon detector", "waveguide",
            # chip design / compute
            "risc-v", "chip design", "an asic", "asic design", "application-specific integrated circuit",
            "system-on-chip", "system on chip", "chiplet", "electronic design automation",
            "processor design", "processor architecture", "ai accelerator", "hardware accelerator",
            "fpga", "integrated circuit", "microprocessor", "microcontroller", "cmos", "transistor",
            "microchip", "semiconductor chip", "silicon chip",
            # MEMS / packaging
            "mems", "microelectromechanical", "micro-electro-mechanical",
            "semiconductor packaging", "advanced packaging", "heterogeneous integration",
            "3d integration", "through-silicon via", "wafer bonding", "hybrid bonding",
            "wafer-level packaging", "flip-chip",
            # neuromorphic / novel devices
            "neuromorphic", "memristor", "spintronic", "in-memory computing", "phase-change memory",
            # 2D materials / growth
            "2d material", "two-dimensional material", "graphene", "transition metal dichalcogenide",
            "mos2", "hexagonal boron nitride", "epitaxy", "epitaxial", "mocvd", "molecular beam epitaxy",
            "semiconductor", "microelectronic", "nanoelectronic", "photonic", "wafer",
        ],
        "application_terms": [
            "electric vehicle", "inverter", "power conversion", "charging", "high voltage",
            "high-voltage", "data centre", "data center", "datacom", "telecom",
            "optical communication", "optical interconnect", "interconnect", "5g", "6g",
            "radio frequency", "rf power", "radar", "lidar", "satellite", "aerospace", "automotive",
            "quantum computing", "quantum technolog", "artificial intelligence", "machine learning",
            "edge computing", "computing", "low power", "low-power", "energy-efficient",
            "energy efficient", "energy efficiency", "sensor", "sensing", "imaging", "display",
            "foundry", "bandwidth", "renewable", "grid",
        ],
        # Generic words: they still help an abstract pass the domain gate, but earn no
        # topic-proximity points, so "semiconductor ... manufacturing" can't outrank
        # "GaN HEMT" or "silicon photonics". All application terms are treated as weak too.
        "weak_terms": [
            "semiconductor", "photonic", "wafer", "transistor", "cmos", "integrated circuit",
            "microelectronic", "nanoelectronic", "waveguide", "microchip", "silicon chip",
            "semiconductor chip", "microcontroller", "microprocessor", "fpga", "epitaxial",
            "power electronics", "power device", "power module", "graphene", "mems",
        ],
        "strong_terms": [
            "compound semiconductor", "silicon carbide", "gallium nitride", "gallium oxide",
            "indium phosphide", "wide bandgap semiconductor", "wide-bandgap semiconductor",
            "power semiconductor", "silicon photonics", "photonic integrated circuit",
            "integrated photonics", "co-packaged optics", "thin-film lithium niobate",
            "risc-v", "chip design", "chiplet", "electronic design automation",
            "semiconductor packaging", "advanced packaging", "heterogeneous integration",
            "neuromorphic", "memristor", "gan-on-si", "gan hemt", "sic mosfet",
        ],
        "gtr_search_terms": [
            "compound semiconductor", "silicon carbide", "gallium nitride",
            "silicon photonics", "photonic integrated circuit", "RISC-V", "chip design",
            "MEMS", "power electronics", "semiconductor packaging", "neuromorphic",
            "2D materials",
        ],
        "priority_funders": {"EPSRC", "Innovate UK", "STFC"},
        "cpc_classes": [
            "H01L", "H10D", "H10H", "H10F", "H10B", "H10N", "G02B6/12", "G02F1",
            "H01S5", "B81B", "B81C", "G06F30", "G06F15/78", "G06N3/063", "H02M", "C30B",
        ],
        # Sector bodies that appear on grants but are not ventures. Matched as
        # case-insensitive substrings; 'catapult' and 'fraunhofer' are already global.
        "extra_academic_markers": [
            "csa catapult", "compound semiconductor applications", "compound semiconductor centre",
            "csconnected", "cs connected", "uk semiconductor centre", "national epitaxy facility",
            "photonics leadership group", "photondelta", "photonhub", "photonics21",
            "european photonics industry consortium", "technology scotland", "photonics scotland",
            "silicon catalyst", "knowledge transfer network", "innovate uk business connect",
            "imec", "cea-leti", "commissariat a l energie", "tyndall", "silicon saxony",
            "joanneum", "sintef", "toegepast natuurwetenschappelijk", "consiglio nazionale",
            "facilities council", "electronics skills foundation",
            # seen in the first live run (3 Dec 2026): research labs, test houses, consultancies
            "angewandte mikro und optoelektronik", "silicon austria labs", "tuv nord",
            "alter technology", "eura ag", "oboe ipr", "manufacturing technology centre", "sciprom",
        ],
        # Upper-case, word-bounded. A leading '^' anchors to the start of the name, so
        # 'Arm Limited' hits but 'Robotic Arm Ltd' does not.
        "extra_large_corporates": [
            "^ARM LIMITED", "^ARM LTD", "^ARM HOLDINGS", "^ARM UK", "INTEL", "TSMC",
            "TAIWAN SEMICONDUCTOR", "NXP", "STMICROELECTRONICS", "ST MICROELECTRONICS",
            "SAMSUNG", "WOLFSPEED", "CREE",
            # further incumbents (not in the brief, added for the same reason)
            "ASML", "QUALCOMM", "NVIDIA", "BROADCOM", "TEXAS INSTRUMENTS", "ANALOG DEVICES",
            "RENESAS", "ONSEMI", "ON SEMICONDUCTOR", "GLOBALFOUNDRIES", "X-FAB", "AMS OSRAM",
            "OSRAM", "NEXPERIA", "VISHAY", "MICROCHIP TECHNOLOGY", "IQE", "OXFORD INSTRUMENTS",
            "COHERENT", "LUMENTUM", "AIXTRON", "SPTS", "SONY", "IBM", "HUAWEI", "NOKIA",
            "ERICSSON", "BRITISH TELECOMMUNICATIONS", "THALES", "BAE SYSTEMS", "LEONARDO",
            "AIRBUS", "ROLLS-ROYCE", "JAGUAR LAND ROVER", "MELLANOX", "TOSHIBA", "SEAGATE",
            "TELEDYNE", "SENKO", "FILTRONIC",
        ],
        "ip_categories": {
            "wide-bandgap power devices": {
                # leading spaces matter: "gan " alone matches "began", "sic " matches "basic"
                "terms": ["silicon carbide", " sic ", " sic-", "4h-sic", "3c-sic", "gallium nitride",
                          " gan ", " gan-",
                          "gallium oxide", "ga2o3", "wide bandgap", "wide-bandgap",
                          "power semiconductor", "power device", "power module"],
                "cpc": ["H10D", "H01L21/02", "H02M"], "weight": 1.0,
            },
            "photonic integration": {
                "terms": ["silicon photonic", "integrated photonic", "photonic integrated", "photonic chip",
                          "silicon nitride waveguide", "lithium niobate", "co-packaged optics",
                          "optical transceiver", "vcsel", "laser diode", "semiconductor laser",
                          "quantum dot laser", "indium phosphide", "micro-led", "microled", "photodetector"],
                "cpc": ["G02B6/12", "G02F1", "H01S5", "H10H"], "weight": 1.0,
            },
            "packaging and heterogeneous integration": {
                "terms": ["semiconductor packaging", "advanced packaging", "chip packaging",
                          "heterogeneous integration", "3d integration", "through-silicon via",
                          "wafer bonding", "hybrid bonding", "flip-chip", "chiplet"],
                "cpc": ["H01L23", "H01L25", "H01L21/50"], "weight": 1.0,
            },
            "neuromorphic and novel memory": {
                "terms": ["neuromorphic", "memristor", "spintronic", "in-memory computing", "phase-change memory"],
                "cpc": ["G06N3/063", "H10B", "H10N"], "weight": 1.0,
            },
            "epitaxy and materials growth": {
                "terms": ["epitax", "mocvd", "molecular beam epitaxy", "crystal growth",
                          "sic wafer", "sic substrate", "gan substrate"],
                "cpc": ["C30B", "C23C16", "H01L21/02"], "weight": 0.9,
            },
            "MEMS": {
                "terms": ["mems", "microelectromechanical", "micro-electro-mechanical"],
                "cpc": ["B81B", "B81C"], "weight": 0.8,
            },
            "2D materials": {
                "terms": ["graphene", "2d material", "two-dimensional material",
                          "transition metal dichalcogenide", "mos2", "hexagonal boron nitride"],
                "cpc": ["C01B32/182", "H10K", "H01L29/16"], "weight": 0.8,
            },
            # Design IP is often kept as trade secret / licensed RTL rather than patented,
            # so a patent search tells you less here.
            "chip design and architecture": {
                "terms": ["risc-v", "chip design", " asic", "system-on-chip", "system on chip",
                          "electronic design automation", "processor", "accelerator", "fpga"],
                "cpc": ["G06F30", "G06F15/78", "G06F9/30"], "weight": 0.6,
            },
        },
    },
    "quantum": {
        "label": "quantum technologies (computing, sensing, timing, communications, enabling hardware)",
        "title": "Quantum Venture Scout",
        "platform_terms": [
            "qubit", "superconducting", "josephson", "trapped ion", "trapped-ion",
            "ion trap", "neutral atom", "cold atom", "ultracold atom", "rydberg",
            "silicon spin", "spin qubit", "photonic quantum", "single photon",
            "single-photon", "entangled photon", "entanglement", "squeezed light",
            "nitrogen-vacancy", "nv centre", "nv center", "quantum dot",
            "optical lattice", "atom interferometer", "atom interferometry",
            "optically pumped magnetometer", "atomic magnetometer",
            "quantum magnetometer", "atomic clock", "optical clock",
            "cryogenic", "cryostat", "dilution refrigerator", "cryo-cmos",
            "quantum memory", "quantum error correction", "error correction",
            "quantum algorithm", "quantum annealing", "quantum compiler",
        ],
        "application_terms": [
            "quantum computing", "quantum computer", "quantum computation",
            "quantum sensing", "quantum sensor", "quantum communication",
            "quantum key distribution", "qkd", "quantum network", "quantum internet",
            "quantum-safe", "quantum safe", "quantum secure", "quantum simulation",
            "quantum software", "quantum advantage", "fault-tolerant", "fault tolerant",
            "quantum imaging", "quantum navigation", "quantum timing",
            "positioning, navigation and timing", "pnt", "gravimetry", "gravimeter",
            "magnetoencephalography", "quantum technolog",
        ],
        "strong_terms": [
            "superconducting qubit", "trapped-ion quantum", "trapped ion quantum",
            "silicon spin qubit", "photonic quantum comput", "neutral atom quantum",
            "quantum key distribution", "atomic clock", "optical atomic clock",
            "chip-scale atomic clock", "quantum gravimeter", "cold atom interferomet",
            "optically pumped magnetometer", "quantum error correction",
            "quantum computer", "quantum sensor", "dilution refrigerator",
            "quantum software", "quantum network",
        ],
        "gtr_search_terms": [
            "quantum computing", "quantum sensing", "quantum communication",
            "quantum key distribution", "atomic clock", "superconducting qubit",
            "trapped ion", "silicon spin qubit", "photonic quantum",
            "quantum software", "cryogenic",
        ],
        "priority_funders": {"EPSRC", "Innovate UK", "STFC"},
        # National labs, NQCC (hosted by STFC/UKRI), hubs and Catapults are not
        # ventures. "catapult" and NPL are already in the base markers.
        "extra_academic_markers": [
            "national quantum computing centre", "nqcc", "quantum hub",
            "technology hub", "facilities council",
            "uk research and innovation", "defence science and technology",
        ],
        "extra_large_corporates": [
            "IBM", "GOOGLE", "TOSHIBA", "BT", "BRITISH TELECOMMUNICATIONS",
            "AIRBUS", "THALES",
        ],
        "org_stoplist": [
            "NPL", "NATIONAL PHYSICAL LABORATORY", "NATIONAL QUANTUM COMPUTING CENTRE",
        ],
        # The UK Quantum Technology Hubs (and their partnership-resource calls)
        # are big academic programme grants; drop them by title.
        "title_stoplist": [r"\bhubs?\b"],
        "cpc_classes": ["G06N10", "H04L9", "B82Y10", "G04F5", "G01R33", "H10N60", "G01V7"],
        "gtr_max_pages": 20,
        "company_led_list": True,
        # Leading UK quantum firms (Riverlane, M Squared) have 14-16 projects each.
        "max_projects_per_venture": 30,
    },
    # Applied AI in deep-tech sectors: AI/ML used for science, health,
    # materials, engineering and manufacturing. Generic SaaS, marketing and
    # consumer apps are out of scope, so a signal needs an AI method AND a
    # deep-tech application (or one of the strong combined phrases).
    "ai": {
        "title": "AI Venture Scout",
        # Word-bounded matching (shared with climate): "fusion" no longer fires inside
        # "diffusion", plurals and hyphen/space spellings are handled.
        "word_boundaries": True,
        "label": "applied AI in deep tech (science, health, materials, engineering, manufacturing)",
        "platform_terms": [
            "machine learning", "machine-learning", "deep learning", "deep-learning",
            "artificial intelligence", "neural network", "reinforcement learning",
            "generative model", "generative ai", "foundation model", "large language model",
            "language model", "llm", "transformer model", "graph neural network",
            "computer vision", "physics-informed", "surrogate model", "active learning",
            "bayesian optimisation", "bayesian optimization", "diffusion model",
            "self-supervised", "federated learning", "ai-driven", "ai-enabled",
            "ai-powered", "ai-based", "ai model", "ml model", "neuromorphic",
            "autonomous agent",
        ],
        "application_terms": [
            # life sciences & health
            "drug discovery", "drug design", "protein", "antibody", "molecular",
            "genomic", "genomics", "single-cell", "synthetic biology", "biology",
            "medical imaging", "radiology", "pathology", "histopathology", "diagnostic",
            "clinical", "biomarker",
            # materials, chemistry, energy
            "materials discovery", "materials science", "material design", "chemistry",
            "catalyst", "polymer", "battery", "electrolyte", "alloy", "crystal structure",
            "energy system", "power grid", "nuclear fusion", "fusion energy", "quantum",
            # engineering & manufacturing
            "manufacturing", "industrial", "robotics", "robot", "semiconductor",
            "chip design", "engineering design", "simulation", "computational fluid dynamics",
            "cfd", "aerospace", "automotive", "predictive maintenance", "quality inspection",
            "process control", "structural health monitoring", "additive manufacturing",
            "digital twin",
            # earth & agriculture
            "earth observation", "satellite imagery", "weather forecasting", "climate model",
            "agriculture", "crop yield", "crops",
        ],
        "strong_terms": [
            "ai for science", "ai-driven drug discovery", "ai drug discovery",
            "machine learning for drug discovery", "generative chemistry", "protein design",
            "protein language model", "materials informatics", "ai for materials",
            "ai-driven materials discovery", "physics-informed neural network",
            "physics-informed machine learning", "scientific machine learning",
            "machine learning potential", "machine-learned interatomic potential",
            "machine learning interatomic potential", "autonomous laboratory",
            "self-driving lab", "self-driving laboratory", "computational pathology",
            "foundation model for biology", "biological foundation model", "robot learning",
            "embodied ai", "neural surrogate", "ai chip", "ai accelerator",
            "neuromorphic computing", "neuromorphic hardware", "ai for engineering",
            "machine learning for manufacturing", "ai weather model",
        ],
        "gtr_search_terms": [
            "machine learning drug discovery", "artificial intelligence materials discovery",
            "physics-informed machine learning", "machine learning manufacturing",
            "artificial intelligence robotics", "deep learning medical imaging",
            "computational pathology", "generative AI chemistry", "self-driving laboratory",
            "machine learning semiconductor", "AI engineering simulation",
            "machine learning protein design", "AI predictive maintenance",
            "neuromorphic computing", "machine learning weather climate",
            "artificial intelligence agriculture",
        ],
        "priority_funders": {"Innovate UK", "EPSRC", "BBSRC", "MRC", "STFC"},
        # Big tech, IT services and industrial majors: they publish and appear in
        # consortia but are not the early-stage ventures this scout looks for.
        "extra_large_corporates": [
            "GOOGLE", "DEEPMIND", "MICROSOFT", "META PLATFORMS", "FACEBOOK", "AMAZON",
            "APPLE INC", "NVIDIA", "IBM", "INTEL", "HUAWEI", "SAMSUNG", "QUALCOMM", "ORACLE",
            "SAP SE", "BAIDU", "ALIBABA", "TENCENT", "BYTEDANCE", "TATA", "INFOSYS", "WIPRO",
            "HCL", "TECH MAHINDRA", "RELIANCE", "ACCENTURE", "DELOITTE", "PRICEWATERHOUSECOOPERS",
            "KPMG", "ERICSSON", "NOKIA", "BAE SYSTEMS", "ROLLS-ROYCE", "AIRBUS", "THALES",
            "GLAXOSMITHKLINE", "GSK", "NOVO NORDISK", "BRITISH TELECOMMUNICATIONS", "BT GROUP",
            "VODAFONE", "SHELL", "BP", "UNILEVER", "OPENAI", "ANTHROPIC", "HUAWEI TECHNOLOGIES",
            "SONY", "TOYOTA", "VOLKSWAGEN", "BMW", "MERCEDES", "SCHNEIDER ELECTRIC", "ABB",
            "ADOBE", "SALESFORCE", "CISCO", "DELL", "HEWLETT", "LARSEN", "INFINEON", "STMICROELECTRONICS",
            "ASML", "ARM LIMITED", "ARM LTD", "GRAPHCORE", "APPLE", "META", "VISA", "MASTERCARD",
            "J.P. MORGAN", "JPMORGAN", "GOLDMAN SACHS", "LLOYDS", "HSBC", "BARCLAYS", "FUJITSU",
            "SPOTIFY", "HONDA", "BOSTON CONSULTING", "MCKINSEY", "COHERE", "ELSEVIER", "SPRINGER",
            "SYSTEMS, APPLICATIONS", "BLOOMBERG", "THOMSON REUTERS", "PHILIPS", "NOKIA BELL",
            "CADENCE DESIGN", "SYNOPSYS", "SIEMENS INDUSTRY SOFTWARE", "MISTRAL AI", "BASF",
            "SYNGENTA", "L'OREAL", "L'ORÉAL", "CRITEO", "CHIESI", "NORDEX", "EVONIK", "AIR LIQUIDE",
            "SAFRAN", "BOEHRINGER", "SERVIER", "DASSAULT", "KUKA", "JOHNSON MATTHEY",
        ],
        # Research bodies specific to AI that the generic academic markers miss.
        "extra_academic_markers": [
            "alan turing", "hartree centre", "inria", "dfki", "ellis unit", "cineca",
            "barcelona supercomputing", "iit ", "indian institute", "iisc", "tifr", "csir",
            "c-dac", "centre for development of advanced computing", "allen institute",
            # seen in the first live run (3 Dec 2026): hospital groups and research GmbHs
            "humanitas", "angewandte mikro", "istituto", "instituto", "fondazione",
            "know center", "flanders make", "virtual vehicle", "cenaero", "risc software",
            "knowledge centre", "mercator ocean", "tecnalia", "eurecat", "ikerlan", "ideko",
            "sintef", "vito ", "imec", "cea-list", "centre tecnol", "research gmbh",
        ],
        "cpc_classes": ["G06N", "G06N3", "G06N20", "G16B40", "G16C20", "G16H50", "G06V", "G05B13"],
    },
    # Robotics hardware: manipulation, mobile/legged, surgical, agri, inspection,
    # exoskeletons. Word-bounded matching (so "robot" does not fire inside other
    # words; plural forms match automatically). Stoplists were tuned on the first
    # two Actions runs (3 Dec 2026) after reading the top 30 by eye.
    "robotics": {
        "label": "robotics (manipulation, mobile & legged, surgical, agri, inspection, exoskeletons)",
        "title": "Robotics Venture Scout",
        "word_boundaries": True,
        "platform_terms": [
            "robot", "robotic", "robotics", "robotic arm", "robot arm",
            "manipulator", "end effector", "gripper", "dexterous manipulation",
            "soft actuator", "actuator", "exosuit", "teleoperation", "teleoperated",
            "telerobotic", "telerobotics", "cobot", "quadruped", "biped", "bipedal",
            "mobile robot", "autonomous navigation", "motion planning", "path planning",
            "slam", "haptic", "haptics", "unmanned ground vehicle",
            "microrobot", "microrobotic", "microrobotics",
        ],
        # Ambiguous words that only count with a robotics context: insect/crustacean
        # "exoskeleton", primate "grasping", "legged" animals, "humanoid" in biology.
        "guarded_platform_terms": {
            "exoskeleton": r"robot|wearable|rehabilitat|assistive|powered|actuat|motori[sz]ed|"
                           r"gait|stroke|spinal|lifting|industrial|worker|soldier|orthos",
            "grasping": r"robot|gripper|manipulat|end.effector",
            "legged": r"robot|locomotion control|actuat",
            "humanoid": r"robot",
        },
        "application_terms": [
            "manufacturing", "factory", "factories", "assembly", "automation", "automated",
            "warehouse", "logistics", "order picking", "picking", "agriculture",
            "agricultural", "agri-tech", "agritech", "harvesting", "harvest",
            "horticulture", "horticultural", "farm", "farming", "crop", "inspection",
            "maintenance", "asset integrity", "nuclear", "decommissioning", "offshore",
            "subsea", "hazardous environment", "surgery", "surgical", "minimally invasive",
            "rehabilitation", "assistive", "mobility", "social care", "care home",
            "construction", "food processing", "recycling", "waste sorting",
            "laboratory automation", "commercialisation", "commercialization",
        ],
        "strong_terms": [
            "robotic manipulation", "soft robot", "soft robotic", "soft robotics",
            "autonomous mobile robot", "robotic grasping", "robotic exoskeleton",
            "powered exoskeleton", "wearable exoskeleton", "wearable robot",
            "wearable robotics", "surgical robot", "surgical robotics",
            "robot-assisted surgery", "robotic surgery", "robotic assisted surgery",
            "agricultural robot", "agricultural robotics", "agri-robotics",
            "harvesting robot", "robotic harvesting", "inspection robot",
            "robotic inspection", "collaborative robot", "legged robot",
            "quadruped robot", "swarm robot", "swarm robotics", "robotic teleoperation",
            "humanoid robot", "robotic arm", "robotic gripper",
        ],
        "gtr_search_terms": [
            "robotic manipulation", "soft robotics", "autonomous mobile robot",
            "robotic grasping", "exoskeleton", "surgical robot",
            "agricultural robot", "inspection robot", "collaborative robot",
            "legged robot", "swarm robotics", "teleoperation", "humanoid robot",
        ],
        "priority_funders": {"EPSRC", "Innovate UK", "STFC", "BBSRC", "NIHR"},
        # Research bodies, catapults and their centres, agri-tech centres and standards
        # consortia: word-bounded, never companies (also blocks the Innovate UK lead
        # inference in sources/gtr.py). "catapult" is already a base marker.
        "research_bodies": [
            "Bristol Robotics Laboratory", "Bristol Robotics Lab", "National Robotarium",
            "Robotarium", "High Value Manufacturing Catapult", "HVM Catapult",
            "Connected Places Catapult", "Manufacturing Technology Centre", "MTC",
            "Advanced Manufacturing Research Centre", "AMRC", "National Composites Centre",
            "Advanced Forming Research Centre", "UK Agri-Tech Centre", "Agri-EPI Centre",
            "Crop Health and Protection", "Agrimetrics",
            "Centre for Innovation Excellence in Livestock", "The Open Group",
            "Innovation Park", "ACMIT", "Austrian Center for Medical Innovation",
        ],
        # Trial hosts and end users on agri-robotics grants (farms, growers, family
        # businesses): they lead or partner but are not the robotics venture.
        "non_venture_name_patterns": [
            r"\bfarms?\b", r"\bfarming\b", r"\bvineyards?\b", r"\bgrowers\b",
            r"\bnurseries\b", r"&\s*sons?\b", r"\bcambridge asparagus\b",
            r"\bhaygrove\b", r"\baps produce\b",
        ],
        "extra_large_corporates": [
            "ABB", "FANUC", "KUKA", "BAE SYSTEMS", "ROLLS-ROYCE", "ROLLS ROYCE",
            "BOSTON DYNAMICS",
            # added after the first-run review
            "SMITH AND NEPHEW", "SMITH & NEPHEW", "ASSOCIATED BRITISH FOODS",
            "THALES",
        ],
        "cpc_classes": ["B25J", "B62D57", "A61B34", "A61H3", "G05D1", "A01D46"],
    },
}

DOMAIN_NAME = os.environ.get("SCOUT_DOMAIN", "medtech").strip().lower() or "medtech"
if DOMAIN_NAME not in PROFILES:
    raise SystemExit(
        f"Unknown SCOUT_DOMAIN {DOMAIN_NAME!r}; choose one of {sorted(PROFILES)}"
    )
_PROFILE = PROFILES[DOMAIN_NAME]

DOMAIN_LABEL = _PROFILE["label"]
DOMAIN_TITLE = _PROFILE.get("title") or f"{DOMAIN_NAME.capitalize()} Venture Scout"
if DOMAIN_NAME == "medtech":
    DOMAIN_TITLE = "Medtech Venture Scout"
IP_CATEGORIES: dict[str, dict] = _PROFILE.get("ip_categories", {})
# Terms that count for the domain gate but earn no topic-proximity points (empty for
# medtech/climate, so their scoring is unchanged).
WEAK_TERMS: set[str] = (
    {t.lower() for t in _PROFILE.get("weak_terms", [])}
    | ({t.lower() for t in _PROFILE["application_terms"]} if _PROFILE.get("weak_terms") else set())
    | {t.lower() for t in _PROFILE.get("loose_terms", [])}
)
LOOSE_TERMS: set[str] = {t.lower() for t in _PROFILE.get("loose_terms", [])}
PLATFORM_TERMS = _PROFILE["platform_terms"]
APPLICATION_TERMS = _PROFILE["application_terms"]
STRONG_TERMS = _PROFILE["strong_terms"]
PRIORITY_FUNDERS = _PROFILE["priority_funders"]

# Used by the (not yet built) patent source.
_DEFAULT_CPC = {
    "medtech": ["G01N33", "G01N27", "B01L3", "C12Q1", "A61B5", "B01L7", "G01N21"],
    "climate": ["H01M", "C25B", "Y02E", "Y02P", "Y02C", "F24T", "B01D53"],
}
CPC_CLASSES = list(_PROFILE.get("cpc_classes") or _DEFAULT_CPC.get(DOMAIN_NAME, []))

GTR_MAX_PAGES = int(_PROFILE.get("gtr_max_pages", 8))
COMPANY_LED_LIST = bool(_PROFILE.get("company_led_list", False))
# Clusters with more projects than this are treated as hubs and skipped.
MAX_PROJECTS_PER_VENTURE = int(_PROFILE.get("max_projects_per_venture", 12))

_TITLE_STOPLIST_RE = (
    re.compile("|".join(_PROFILE["title_stoplist"]), re.I)
    if _PROFILE.get("title_stoplist") else None
)


def is_stoplisted_title(title: str) -> bool:
    """True if a project title matches the profile's title stoplist (e.g. the
    UK Quantum Technology Hubs). Such projects are dropped at the source."""
    return bool(_TITLE_STOPLIST_RE and title and _TITLE_STOPLIST_RE.search(title))

# --- Optional profile extras --------------------------------------------------
# Every key below is absent from the medtech profile, so for medtech each of these is empty/off
# and the matching, scoring and company-detection behaviour is exactly what it was before.

SUBSECTORS: dict[str, dict] = _PROFILE.get("subsectors", {})
OTHER_SUBSECTOR_LABEL = _PROFILE.get("other_subsector_label", "Other")
_WORD_BOUNDARIES = bool(_PROFILE.get("word_boundaries"))
_APP_SET = {t.lower() for t in APPLICATION_TERMS}
_STRONG_SET = {t.lower() for t in STRONG_TERMS}


def _term_regex(term: str) -> re.Pattern:
    """Word-bounded regex for one term. Hyphens and spaces are interchangeable and a plural 's' is
    allowed on the last word, so 'heat pump' matches 'heat-pumps' but 'grid' does not match 'gridded'."""
    parts = re.split(r"[\s\-]+", term.strip())
    body = r"[\s\-]+".join(re.escape(p) for p in parts)
    return re.compile(rf"(?<![A-Za-z0-9]){body}(?:s|es)?(?![A-Za-z0-9])", re.I)


class _Terms:
    def __init__(self, terms: list[str]):
        # Hyphen/space spellings are one term ("grid-scale storage" == "grid scale storage").
        unique = {re.sub(r"[\s\-]+", " ", t.lower()): t for t in reversed(terms)}
        # Each term also gets a cheap substring "needle" (its longest word) so the regex only runs on
        # texts that could possibly match; CORDIS is tens of thousands of long abstracts.
        self._res = [
            (max(re.split(r"[\s\-]+", t.lower()), key=len), t.lower(), _term_regex(t))
            for t in unique.values()
        ]

    def hits(self, text: str) -> list[str]:
        lower = text.lower()
        return sorted({t for needle, t, rx in self._res if needle in lower and rx.search(text)})


_STRONG_RE = re.compile("|".join(re.escape(t) for t in STRONG_TERMS), re.I)
_PLATFORM_RE = re.compile("|".join(re.escape(t) for t in PLATFORM_TERMS), re.I)
_APP_RE = re.compile("|".join(re.escape(t) for t in APPLICATION_TERMS), re.I)

if _WORD_BOUNDARIES:
    _STRONG_T = _Terms(STRONG_TERMS)
    _PLATFORM_T = _Terms(PLATFORM_TERMS)
    _APP_T = _Terms(APPLICATION_TERMS)
    _GUARDED = {
        t.lower(): (_term_regex(t), re.compile(ctx, re.I))
        for t, ctx in _PROFILE.get("guarded_platform_terms", {}).items()
    }
VENEER_DECISIVE = set(_PROFILE.get("veneer_decisive_labels", []))
VENTURE_MAX_AGE_YEARS = _PROFILE.get("venture_max_age_years")
SUBSECTOR_MIN_IN_REPORT = int(_PROFILE.get("subsector_min_in_report", 0))
_VENEER = {
    label: re.compile(pattern, re.I) for label, pattern in _PROFILE.get("veneer_patterns", {}).items()
}

# Texts rejected by the climate guards, kept (capped) so the filters can be tuned by eye.
REJECTED: dict[str, tuple[str, str]] = {}
_REJECTED_CAP = 600


def _record_reject(reason: str, text: str) -> None:
    if len(REJECTED) < _REJECTED_CAP:
        REJECTED.setdefault(text[:240], (reason, text[:240]))


def veneer_hits(text: str) -> list[str]:
    """Labels of greenwashing-style wording found in the text (empty for profiles without any)."""
    return [label for label, rx in _VENEER.items() if rx.search(text or "")]


def evidence_tier(terms: list[str]) -> str:
    """'strong' (a STRONG_TERMS phrase fired), 'loose' (the only application words matched are the
    loose boilerplate ones), else 'firm'. Empty string for profiles with no loose terms."""
    if not LOOSE_TERMS:
        return ""
    lower = [t.lower() for t in terms]
    if any(t in _STRONG_SET for t in lower):
        return "strong"
    app = [t for t in lower if t in _APP_SET]
    if app and all(t in LOOSE_TERMS for t in app):
        return "loose"
    return "firm"


def _matches_bounded(text: str) -> tuple[bool, list[str]]:
    strong = _STRONG_T.hits(text)
    plat = set(_PLATFORM_T.hits(text))
    lower = text.lower()
    guarded_hit, guarded_unmet = set(), set()
    for term, (term_rx, ctx_rx) in _GUARDED.items():
        if term in lower and term_rx.search(text):
            (guarded_hit if ctx_rx.search(text) else guarded_unmet).add(term)
    hard = plat | guarded_hit
    if not (strong or hard):
        if guarded_unmet and _APP_T.hits(text):
            _record_reject(f"guard: {', '.join(sorted(guarded_unmet))} without physical-energy context", text)
        return False, []
    app = _APP_T.hits(text)
    if not (strong or app):
        return False, []
    if not strong and not any(a not in LOOSE_TERMS for a in app):
        veneer = veneer_hits(text)
        if veneer:
            _record_reject(f"veneer wording ({'; '.join(veneer)}) with loose climate language only", text)
            return False, []
    return True, sorted(set(strong) | hard) + app


def matches_domain(text: str) -> tuple[bool, list[str]]:
    if not text:
        return False, []
    if _WORD_BOUNDARIES:
        return _matches_bounded(text)
    matched: list[str] = []
    strong = _STRONG_RE.findall(text)
    if strong:
        matched.extend(sorted({m.lower() for m in strong}))
        return True, matched
    plat = _PLATFORM_RE.findall(text)
    app = _APP_RE.findall(text)
    if plat and app:
        matched.extend(sorted({m.lower() for m in plat}))
        matched.extend(sorted({m.lower() for m in app}))
        return True, matched
    return False, []


def gtr_search_terms() -> list[str]:
    return list(_PROFILE["gtr_search_terms"])


# --- Company vs. academic-institution detection -----------------------------

COMPANY_SUFFIXES = [
    "ltd", "limited", "llc", "plc", "inc", "incorporated", "corp", "corporation",
    "gmbh", "sa", "s.a.", "srl", "s.r.l.", "bv", "b.v.", "ag", "ab", "oy",
    "nv", "n.v.", "sarl", "s.a.r.l.", "kft", "sp. z o.o.", "spzoo",
    "sas", "sasu", "s.a.s.", "aps", "spa", "s.p.a.",
]
ACADEMIC_MARKERS = [
    "university", "universit", "college", "institute of", "institute",
    "institut ", "school of", "hospital", "ospedale", "klinikum", "nhs",
    "polytechnic", "academy of", "centre national", "national oceanography centre",
    "fraunhofer", "cnrs", "max planck", "helmholtz", "forschung", "research centre",
    "research center", "competence centre", "competence center", "csem",
    "national physical laboratory", "npl management", "foundation", "fundacion",
    "fundacao", "stichting", "society", "alliance", "ministry",
    "tutkimuskeskus", "catapult", "centre for process innovation",
] + list(_PROFILE.get("extra_academic_markers", []))

_COMPANY_SUFFIX_RE = re.compile(
    r"\b(" + "|".join(re.escape(s) for s in COMPANY_SUFFIXES) + r")\b\.?", re.I
)
_RESEARCH_BODIES = _PROFILE.get("research_bodies", [])
_ACADEMIC_MARKER_RE = re.compile(
    "|".join(
        [re.escape(m) for m in ACADEMIC_MARKERS]
        + ([r"\b(?:" + "|".join(re.escape(b) for b in _RESEARCH_BODIES) + r")\b"] if _RESEARCH_BODIES else [])
    ),
    re.I,
)
# Advisory / certification / offsetting businesses: not technology ventures (climate profile only).
_NON_VENTURE_RE = (
    re.compile("|".join(_PROFILE["non_venture_name_patterns"]), re.I)
    if _PROFILE.get("non_venture_name_patterns") else None
)


def is_non_venture_name(name: str) -> bool:
    return bool(name) and _NON_VENTURE_RE is not None and bool(_NON_VENTURE_RE.search(name))


def is_company_org(name: str) -> bool:
    """True for commercial organisations. Academic / research-centre / hospital /
    non-profit markers win over a legal suffix, so 'Helmholtz Zentrum ... GmbH'
    or 'Polymer Competence Center Leoben GmbH' are NOT companies."""
    if not name:
        return False
    if _ACADEMIC_MARKER_RE.search(name):
        return False
    if is_non_venture_name(name):
        return False
    return bool(_COMPANY_SUFFIX_RE.search(name))


# Large established corporates: they show up in consortia but are not the early-stage
# ventures this tool scouts. They earn no company bonus and never anchor a cluster.
LARGE_CORPORATE_MARKERS = [
    "MEDTRONIC", "SIEMENS", "ROCHE", "ABBOTT", "THERMO FISHER", "BECTON", "DANAHER",
    "PHILIPS", "GE HEALTHCARE", "BIOMERIEUX", "ILLUMINA", "QIAGEN", "AGILENT",
    "JOHNSON & JOHNSON", "JOHNSON AND JOHNSON", "SANOFI", "NOVARTIS", "ASTRAZENECA",
    "GLAXOSMITHKLINE", "PFIZER", "INFINEON", "BOSCH", "BAYER", "MERCK", "BIO-RAD",
    "SYSMEX", "BECKMAN", "HOLOGIC", "PERKINELMER", "REVVITY", "CEPHEID",
] + list(_PROFILE.get("extra_large_corporates", []))

# Exact normalised names (see core.cluster.normalize_org_name / company_key)
# that never anchor a cluster or count as a company lead.
PROFILE_ORG_STOPLIST = {n.upper() for n in _PROFILE.get("org_stoplist", [])}
_LARGE_CORPORATE_RE = re.compile(
    "|".join(
        (r"^\s*" + re.escape(m[1:]) if m.startswith("^") else r"\b" + re.escape(m)) + r"\b"
        for m in LARGE_CORPORATE_MARKERS
    ),
    re.I,
)


def is_large_corporate(name: str) -> bool:
    return bool(name) and bool(_LARGE_CORPORATE_RE.search(name))


# Per-domain state folder (same rule as run.py: medtech keeps the original paths).
from pathlib import Path as _Path

_REPO_ROOT = _Path(__file__).resolve().parent.parent
STATE_DIR = _REPO_ROOT / "state" if DOMAIN_NAME == "medtech" else _REPO_ROOT / "state" / DOMAIN_NAME
WATCHLIST_PATH = _REPO_ROOT / "watchlists" / f"{DOMAIN_NAME}.json"


def explicit_company_orgs(signal) -> list[str]:
    """Organisations a source has itself typed as companies (OpenAlex institution
    type, GitHub/Hugging Face heuristics), minus big corporates and anything with
    an academic marker. Stored by the source client in raw["company_orgs"]."""
    out = []
    for name in (getattr(signal, "raw", None) or {}).get("company_orgs", []) or []:
        if name and not is_large_corporate(name) and not _ACADEMIC_MARKER_RE.search(name):
            out.append(name)
    return out


def any_company_org(organisations: list[str]) -> bool:
    return any(is_company_org(o) and not is_large_corporate(o) for o in organisations)


# --- Commercial vs. academic-track grant classification ---------------------

COMMERCIAL_GRANT_CATEGORY_TERMS = [
    "grant for r&d", "collaborative r&d", "feasibility stud",  # "stud" matches GtR's real "Feasibility Studies"
    "knowledge transfer partnership", "ktp", "smart grant", "innovate uk",
    "fast start",
]
ACADEMIC_GRANT_CATEGORY_TERMS = [
    "studentship", "fellowship", "training grant", "doctoral", "phd",
    "career development", "early career",
]

_COMMERCIAL_CATEGORY_RE = re.compile(
    "|".join(re.escape(t) for t in COMMERCIAL_GRANT_CATEGORY_TERMS), re.I
)
_ACADEMIC_CATEGORY_RE = re.compile(
    "|".join(re.escape(t) for t in ACADEMIC_GRANT_CATEGORY_TERMS), re.I
)


def grant_category_track(category: str) -> str:
    if not category:
        return "neutral"
    if _COMMERCIAL_CATEGORY_RE.search(category):
        return "commercial"
    if _ACADEMIC_CATEGORY_RE.search(category):
        return "academic"
    return "neutral"


# --- Company-led projects ----------------------------------------------------

def lead_org_is_company(signal) -> bool:
    """True when the project's LEAD organisation (GtR LEAD_ORG / CORDIS
    coordinator, stored in raw["lead_org_name"]) is a company that this tool
    scouts: not academic, not a large corporate, not on the stoplist.

    Innovate UK leads with no academic marker count as companies even without
    a Ltd suffix (same inference sources/gtr.py makes)."""
    lead = (signal.raw.get("lead_org_name") or "").strip()
    if not lead:
        return False
    bare = re.sub(r"\s*\([A-Z]{2,3}\)\s*$", "", lead).upper()
    if is_large_corporate(bare) or bare.rstrip(".") in PROFILE_ORG_STOPLIST:
        return False
    if _ACADEMIC_MARKER_RE.search(bare):
        return False
    if is_company_org(bare):
        return True
    return signal.source == "gtr" and (
        bool(signal.raw.get("lead_org_regnum")) or signal.raw.get("funder") == "Innovate UK"
    )
