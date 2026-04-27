#task 2
from typing import Dict, Any
from datetime import date
import requests
import json
from pathlib import Path

OPENEMR_BASE_URL = "https://in-info-web20.luddy.indianapolis.iu.edu/apis/default/fhir"
PRIMARY_CARE_BASE_URL = "http://159.203.105.138:8080/fhir"
HERMES_BASE_URL = "http://159.203.121.13:8080/v1/snomed"

DENTAL_CONDITION_PROFILE = "https://dentalinformatics.online/B581/StructureDefinition/condition-profile"

TASK1_OUTPUT_FILES = [
    Path(__file__).resolve().parent.parent / "data" / "task1_parent_output.txt",
    Path(__file__).resolve().parent.parent / "src" / "data" / "new_primary_care_patient_id.txt",
]


def load_token():
    token_path = Path(__file__).resolve().parent.parent / "src" / "data" / "access_token.json"
    with open(token_path) as f:
        return json.load(f)["access_token"]


def load_task1_ids():
    ids = {}
    for output_file in TASK1_OUTPUT_FILES:
        if not output_file.exists():
            continue
        with open(output_file) as f:
            for line in f:
                if "=" in line:
                    key, value = line.strip().split("=", 1)
                    ids[key] = value.strip().strip('"').strip("'")
        if ids.get("openemr_patient_id") and ids.get("primary_patient_id"):
            return ids["openemr_patient_id"], ids["primary_patient_id"]
    raise FileNotFoundError(
        "Task 1 patient IDs not found. Run task1/task1_parent.py first."
    )

def get_openemr_headers():
    return {
        "Accept": "application/fhir+json",
        "Authorization": f"Bearer {load_token()}"
    }


def get_fhir_json_headers():
    return {
        "Accept": "application/fhir+json",
        "Content-Type": "application/fhir+json"
    }


def get_patient_by_id(base_url: str, patient_id: str):
    url = f"{base_url}/Patient/{patient_id}"
    response = requests.get(url, headers=get_openemr_headers(), timeout=30)
    return response.status_code, response.json()


def get_all_conditions_for_patient(base_url: str, patient_id: str):
    url = f"{base_url}/Condition?patient={patient_id}"
    response = requests.get(url, headers=get_openemr_headers(), timeout=30)
    return response.status_code, response.json()


def get_condition(base_url: str, condition_id: str):
    url = f"{base_url}/Condition/{condition_id}"
    response = requests.get(url, headers=get_openemr_headers(), timeout=30)
    return response.status_code, response.json()


def find_condition_by_name(conditions_data, condition_name: str):
    for entry in conditions_data.get("entry", []):
        condition = entry.get("resource", {})
        code_text = condition.get("code", {}).get("text", "")
        if code_text == condition_name:
            return condition
    return None


def find_child_concept(concept_id: str) -> tuple:
    # Find a child SNOMED concept using Hermes ECL (<! means immediate child)
    url = f"{HERMES_BASE_URL}/search"
    params = {"constraint": f"<! {concept_id}", "maxHits": 1}
    try:
        response = requests.get(url, params=params, timeout=30)
        if response.status_code != 200:
            return None, None
        results = response.json()
        if results:
            child = results[0]
            child_id = str(child.get("conceptId", ""))
            child_term = child.get("preferredTerm") or child.get("term", "")
            return child_id, child_term
    except Exception as e:
        print(f"Hermes child lookup failed: {e}")
    return None, None


def build_target_condition(patient_id: str, condition_text: str, snomed_id: str = None, onset_dt: str = None) -> Dict[str, Any]:
    if not onset_dt:
        onset_dt = date.today().isoformat()
    code_block: Dict[str, Any] = {"text": condition_text}
    if snomed_id:
        code_block["coding"] = [
            {
                "system": "http://snomed.info/sct",
                "code": snomed_id,
                "display": condition_text
            }
        ]
    return {
        "resourceType": "Condition",
        "meta": {
            "profile": [DENTAL_CONDITION_PROFILE]
        },
        "clinicalStatus": {
            "coding": [
                {
                    "system": "http://terminology.hl7.org/CodeSystem/condition-clinical",
                    "code": "active",
                    "display": "Active"
                }
            ]
        },
        "verificationStatus": {
            "coding": [
                {
                    "system": "http://terminology.hl7.org/CodeSystem/condition-ver-status",
                    "code": "confirmed",
                    "display": "Confirmed"
                }
            ]
        },
        "category": [
            {
                "coding": [
                    {
                        "system": "http://terminology.hl7.org/CodeSystem/condition-category",
                        "code": "problem-list-item",
                        "display": "Problem List Item"
                    }
                ],
                "text": "Problem List Item"
            }
        ],
        "severity": {
            "coding": [
                {
                    "system": "http://snomed.info/sct",
                    "code": "6736007",
                    "display": "Moderate severity"
                }
            ],
            "text": "Moderate"
        },
        "code": code_block,
        "Finding Site": [
            {
                "coding": [
                    {
                        "system": "http://snomed.info/sct",
                        "code": "51840005",
                        "display": "Systemic circulatory system structure"
                    }
                ],
                "text": "Systemic circulatory system structure"
            }
        ],
        "subject": {
            "reference": f"Patient/{patient_id}"
        },
        "onsetDateTime": onset_dt
    }


def create_condition(base_url: str, condition_resource: Dict[str, Any]):
    url = f"{base_url}/Condition"
    try:
        response = requests.post(url, headers=get_fhir_json_headers(), json=condition_resource, timeout=60)
        try:
            body = response.json()
        except Exception:
            body = response.text
        return response.status_code, body
    except requests.exceptions.RequestException as e:
        return None, f"Create Condition request failed: {e}"


if __name__ == "__main__":
    print("CODING TASK 2 - CHILD")
    print("Finding a child term for a patient's condition concept")
    print()

    # Step 1: Load patient IDs from Task 1 output
    openemr_patient_id_from_task1, primary_care_patient_id = load_task1_ids()
    patient_id = openemr_patient_id_from_task1

    print(f"Step 1: Retrieving patient with ID: {patient_id}")
    patient_result = get_patient_by_id(OPENEMR_BASE_URL, patient_id)
    print(f"Patient retrieval status: {patient_result[0]}")

    if patient_result[0] != 200:
        print("Failed to retrieve patient. Exiting.")
        exit(1)

    patient = patient_result[1]
    patient_name = patient.get("name", [{}])[0]
    print(f"Patient: {' '.join(patient_name.get('given', []))} {patient_name.get('family', '')}")
    print(f"Birth Date: {patient.get('birthDate', 'N/A')}")
    print()

    # Step 2: finding all conditions for this patient
    print("Step 2: Retrieving all conditions for this patient")
    conditions_result = get_all_conditions_for_patient(OPENEMR_BASE_URL, patient_id)
    print(f"Conditions retrieval status: {conditions_result[0]}")
    print()

    if conditions_result[0] == 200 and conditions_result[1].get("entry"):
        print("All conditions for this patient:")
        for idx, entry in enumerate(conditions_result[1]["entry"], 1):
            condition = entry["resource"]
            print(f"  {idx}. {condition.get('code', {}).get('text', 'No text')}")
        print()
    else:
        print("No conditions found for this patient. Exiting.")
        exit(1)

    # Step 3: Getting one specific condition - Essential Hypertension
    print("Step 3: Selecting condition - Essential Hypertension")
    essential = find_condition_by_name(conditions_result[1], "Essential Hypertension")

    if not essential:
        print("Essential Hypertension not found. Exiting.")
        exit(1)

    print(f"Condition ID: {essential['id']}")
    print(f"Condition text: {essential.get('code', {}).get('text', 'N/A')}")
    print()

    # Step 4: Get the full condition resource and extract the SNOMED concept ID
    one_condition_result = get_condition(OPENEMR_BASE_URL, essential["id"])
    print(f"Single condition retrieval status: {one_condition_result[0]}")
    print()

    concept_id = None
    if one_condition_result[0] == 200:
        one_condition = one_condition_result[1]

        # Extract the SNOMED concept ID from the coding array
        for coding in one_condition.get("code", {}).get("coding", []):
            if coding.get("system") == "http://snomed.info/sct":
                concept_id = coding.get("code")
                print(f"SNOMED Concept ID: {concept_id}")
                print(f"SNOMED Display: {coding.get('display', 'N/A')}")
                break

    if not concept_id:
        # SNOMED code not on the condition in OpenEMR, search Hermes by condition text
        condition_text = essential.get("code", {}).get("text", "Essential Hypertension")
        search_url = f"{HERMES_BASE_URL}/search"
        search_params = {"s": condition_text, "constraint": "<< 64572001", "maxHits": 1}
        hermes_search = requests.get(search_url, params=search_params, timeout=30)
        if hermes_search.status_code == 200 and hermes_search.json():
            hit = hermes_search.json()[0]
            concept_id = str(hit.get("conceptId", ""))
            print(f"Hermes resolved '{condition_text}' -> SNOMED {concept_id} ({hit.get('preferredTerm', '')})")
        else:
            raise Exception(f"Could not resolve SNOMED concept for '{condition_text}' from Hermes")

    print()

    # Step 5: Find a child concept using Hermes ECL
    print("Step 5: Querying Hermes for child SNOMED concept using ECL <! constraint")
    child_id, child_term = find_child_concept(concept_id)

    if not child_id or not child_term:
        raise Exception(f"No child concept found for SNOMED {concept_id} via Hermes ECL. Cannot continue.")

    print(f"Child Concept ID: {child_id}")
    print(f"Child Concept Term: {child_term}")
    print()

    # Step 6: Primary Care patient ID already loaded in Step 1
    print("Step 6: Using Primary Care patient ID from Task 1 output")
    print(f"Using Primary Care Patient ID: {primary_care_patient_id}")
    print()

    print("Step 7: Creating Condition on Primary Care EHR server")
    target_condition = build_target_condition(primary_care_patient_id, child_term, snomed_id=child_id)

    print("Target Condition resource:")
    print(json.dumps(target_condition, indent=2))
    print()

    # Create the condition
    create_condition_result = create_condition(PRIMARY_CARE_BASE_URL, target_condition)
    print(f"Create Condition status: {create_condition_result[0]}")
    print("Create Condition response:")
    print(json.dumps(create_condition_result[1], indent=2) if isinstance(create_condition_result[1], dict) else
          create_condition_result[1])
    print()

    if create_condition_result[0] == 201:
        created_condition_id = None
        if isinstance(create_condition_result[1], dict):
            created_condition_id = create_condition_result[1].get("id")

        if created_condition_id:
            print(f"Successfully created Condition with ID: {created_condition_id}")
        else:
            print("Condition created successfully")
    else:
        print("Failed to create Condition")

    print()
    print("TASK 2 - CHILD COMPLETED")
    print()
    print(f"  {DENTAL_CONDITION_PROFILE}")