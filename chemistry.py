"""Structure validation and descriptors, extending the v2 RDKit calculation."""
import requests
from urllib.parse import quote
from rdkit import Chem, rdBase
from rdkit.Chem import Descriptors, Crippen, rdMolDescriptors

def rdkit_descriptors(smiles):
    from rdkit import Chem
    from rdkit.Chem import Descriptors, Crippen, rdMolDescriptors
    if not isinstance(smiles, str) or not smiles.strip():
        raise ValueError('No SMILES structure was supplied.')
    mol = Chem.MolFromSmiles(smiles.strip())
    if mol is None:
        raise ValueError('RDKit could not parse this SMILES structure.')
    return {'canonical_smiles': Chem.MolToSmiles(mol, canonical=True, isomericSmiles=True), 'formula': rdMolDescriptors.CalcMolFormula(mol), 'molecular_weight': round(float(Descriptors.MolWt(mol)), 3), 'logp': round(float(Crippen.MolLogP(mol)), 3), 'tpsa': round(float(rdMolDescriptors.CalcTPSA(mol)), 3), 'hbd': int(rdMolDescriptors.CalcNumHBD(mol)), 'hba': int(rdMolDescriptors.CalcNumHBA(mol)), 'rotatable_bonds': int(rdMolDescriptors.CalcNumRotatableBonds(mol))}

REFERENCE_STRUCTURES = {
    "aspirin": ("2244", "CC(=O)Oc1ccccc1C(=O)O"),
    "curcumin": ("969516", "COc1cc(/C=C/C(=O)CC(=O)/C=C/c2ccc(O)c(OC)c2)ccc1O"),
    "caffeine": ("2519", "Cn1c(=O)c2c(ncn2C)n(C)c1=O"),
    "paracetamol": ("1983", "CC(=O)Nc1ccc(O)cc1"),
    "ibuprofen": ("3672", "CC(C)Cc1ccc(C(C)C(=O)O)cc1"),
}


def prepare_structure(smiles, name="Submitted structure", cid="", source="User-supplied SMILES"):
    if not isinstance(smiles, str) or len(smiles) > 4000:
        raise ValueError("Supply a SMILES string of at most 4,000 characters.")
    mol = Chem.MolFromSmiles(smiles.strip())
    if mol is None or mol.GetNumAtoms() == 0:
        raise ValueError("The structure is empty or RDKit cannot parse this SMILES.")
    if mol.GetNumAtoms() > 200:
        raise ValueError("This release accepts small molecules with at most 200 atoms.")
    if len(Chem.GetMolFrags(mol)) != 1:
        raise ValueError("Supply one connected molecule. Select the intended parent structure for a salt.")
    if any(atom.GetAtomicNum() not in {1, 5, 6, 7, 8, 9, 14, 15, 16, 17, 35, 53}
           for atom in mol.GetAtoms()):
        raise ValueError("The prediction workflow accepts organic small molecules with supported elements.")
    descriptors = rdkit_descriptors(smiles)
    warnings = []
    if Chem.GetFormalCharge(mol):
        warnings.append("The submitted molecule is charged. Review its form for the intended model.")
    if any(label == "?" for _, label in Chem.FindMolChiralCenters(mol, includeUnassigned=True)):
        warnings.append("One or more atom stereocenters are unspecified.")
    unspecified_bonds = [
        info for info in Chem.FindPotentialStereo(mol)
        if info.type == Chem.StereoType.Bond_Double and info.specified == Chem.StereoSpecified.Unspecified
    ]
    if unspecified_bonds:
        warnings.append("One or more potential alkene stereochemical configurations are unspecified.")
    violations = sum([
        descriptors["molecular_weight"] > 500, descriptors["logp"] > 5,
        descriptors["hbd"] > 5, descriptors["hba"] > 10
    ])
    descriptors["lipinski_violations"] = violations
    from rdkit.Chem.QED import qed
    descriptors["qed"] = round(float(qed(mol)), 4)
    return {
        "name": str(name).strip()[:200] or "Submitted structure",
        "cid": str(cid).strip(), "input_smiles": smiles.strip(),
        "inchikey": Chem.MolToInchiKey(mol), "structure_source": source,
        "rdkit_version": rdBase.rdkitVersion, "warnings": warnings, "descriptors": descriptors,
    }


def lookup_compound(query, input_kind="Name / CID"):
    query = query.strip()
    if not query:
        raise ValueError("Enter a compound name, CID or SMILES.")
    if input_kind == "SMILES":
        return prepare_structure(query)
    if input_kind == "Offline reference":
        name = query.lower()
        if name not in REFERENCE_STRUCTURES:
            name = next((key for key, item in REFERENCE_STRUCTURES.items() if item[0] == query), "")
        if name not in REFERENCE_STRUCTURES:
            raise ValueError("Offline references include aspirin, curcumin, caffeine, paracetamol and ibuprofen.")
        cid, smiles = REFERENCE_STRUCTURES[name]
        return prepare_structure(smiles, name.title(), cid, "Bundled reference structure; live PubChem verification pending")
    namespace = "cid" if query.isdigit() else "name"
    props = "MolecularFormula,MolecularWeight,SMILES,InChIKey,IUPACName"
    url = f"https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/{namespace}/{quote(query, safe='')}/property/{props}/JSON"
    response = requests.get(url, timeout=(5, 20), headers={"User-Agent": "MoleculeInsight/3.0 academic research"})
    if response.status_code == 404:
        raise ValueError("No compound matched this query. Use a CID or supply SMILES.")
    if response.status_code == 429:
        raise ValueError("PubChem is rate-limiting requests. Retry later or use SMILES.")
    response.raise_for_status()
    properties = response.json()["PropertyTable"]["Properties"]
    if len(properties) != 1:
        raise ValueError("The name resolves to several compounds. Supply the intended CID.")
    item = properties[0]
    smiles = item.get("SMILES") or item.get("IsomericSMILES")
    if not smiles:
        raise ValueError("PubChem did not return a stereochemistry-capable SMILES.")
    record = prepare_structure(smiles, query if not query.isdigit() else item.get("IUPACName", query),
                               item["CID"], "PubChem PUG-REST")
    if not item.get("InChIKey") or record["inchikey"] != item["InChIKey"]:
        raise ValueError("The structure identifier did not match PubChem. Review the compound before analysis.")
    return record


DESCRIPTOR_UNITS = {
    "molecular_weight": "g/mol", "logp": "log-ratio", "tpsa": "Å²",
    "hbd": "count", "hba": "count", "rotatable_bonds": "count",
    "lipinski_violations": "count", "qed": "0–1"
}
