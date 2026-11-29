"""Reader-facing definitions and rule calculations shared by the app and reports."""

PROPERTIES = {
    "molecular_weight": ("Molecular weight", "g/mol", "How heavy one mole of the molecule is.", 500),
    "logp": ("Lipophilicity (LogP)", "log-ratio", "How strongly the neutral structure prefers an oily environment over water.", 5),
    "tpsa": ("Polar surface area (TPSA)", "Å²", "The surface associated with polar atoms, useful when considering membrane passage.", None),
    "hbd": ("Hydrogen-bond donors", "count", "Groups that can donate a hydrogen bond.", 5),
    "hba": ("Hydrogen-bond acceptors", "count", "Atoms that can accept a hydrogen bond.", 10),
    "rotatable_bonds": ("Rotatable bonds", "count", "A count of bonds that contribute to molecular flexibility.", None),
    "qed": ("Druglikeness (QED)", "0–1", "A summary of druglike structural features calculated by RDKit.", None),
}
CATEGORY_HELP = {
    "Absorption": "How a compound may enter the body or move across a membrane.",
    "Distribution": "How a compound may spread into tissues after entering the bloodstream.",
    "Metabolism": "How enzymes may process the compound or interact with it.",
    "Excretion": "How the body may remove the compound.",
    "Toxicity": "Model estimates of specific harmful effects measured in the source datasets.",
    "Physicochemical": "Physical and chemical properties of the molecular structure.",
}
ENDPOINT_HELP = {
    "HIA_Hou": "Human intestinal absorption, based on the source dataset's class definition.",
    "Bioavailability_Ma": "Oral bioavailability, based on the source dataset's class definition.",
    "Solubility_AqSolDB": "Estimated aqueous solubility on the logarithmic scale shown.",
    "Lipophilicity_AstraZeneca": "A model estimate of lipophilicity using its source dataset.",
    "HydrationFreeEnergy_FreeSolv": "Energy change associated with transferring a molecule into water.",
    "Caco2_Wang": "Permeability measured using a Caco-2 intestinal cell model.",
    "PAMPA_NCATS": "Permeability measured using an artificial membrane assay.",
    "Pgp_Broccatelli": "Interaction with the P-glycoprotein transport system, specifically inhibition in this endpoint.",
    "BBB_Martins": "Blood-brain barrier penetration, based on the source dataset's classes.",
    "PPBR_AZ": "Estimated fraction bound to plasma proteins, expressed as a percentage.",
    "VDss_Lombardo": "Estimated volume of distribution at steady state.",
    "Half_Life_Obach": "Estimated elimination half-life in the source data.",
    "Clearance_Hepatocyte_AZ": "Estimated clearance measured with a hepatocyte assay.",
    "Clearance_Microsome_AZ": "Estimated clearance measured with a microsomal assay.",
    "hERG": "A model of hERG channel inhibition, a specific cardiac safety screening endpoint.",
    "AMES": "A model of the Ames bacterial mutagenicity assay outcome.",
    "DILI": "A model of drug-induced liver injury labels in the source dataset.",
    "ClinTox": "A model of clinical toxicity labels in the source dataset.",
    "Carcinogens_Lagunin": "A model of carcinogenicity labels in the source dataset.",
}
RULES = [
    ("molecular_weight", 500),
    ("logp", 5),
    ("hbd", 5),
    ("hba", 10),
]


def rule_rows(record):
    values = record["descriptors"]
    return [
        {"Property": PROPERTIES[key][0], "Value": values[key], "Unit": PROPERTIES[key][1],
         "Reference maximum": limit,
         "Result": "Within reference" if values[key] <= limit else "Above reference"}
        for key, limit in RULES
    ]


def endpoint_explanation(row):
    return ENDPOINT_HELP.get(row["endpoint"], CATEGORY_HELP.get(
        row.get("category", ""), "See the linked source dataset for the endpoint and class definition."))
