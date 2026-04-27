from typing import Dict, Any
import requests
import json
from pathlib import Path

OPENEMR_BASE_URL = "https://in-info-web20.luddy.indianapolis.iu.edu/apis/default/fhir"
PRIMARY_CARE_BASE_URL = "http://159.203.105.138:8080/fhir"
HERMES_BASE_URL = "http://159.203.121.13:8080/v1/snomed"

US_CORE_CONDITION_PROFILE = "http://hl7.org/fhir/us/core/StructureDefinition/us-core-condition-problems-health-concerns"


def load_token():
    token_path = Path(__file__).resolve().parent.parent / "src" / "data" / "access_token.json"
    with open(token_path) as f:
        return json.load(f)["access_token"]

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


def get_snomed_extended(base_url: str, concept_id: str):
    url = f"{base_url}/concepts/{concept_id}/extended"
    try:
        response = requests.get(url, timeout=60)
        try:
            body = response.json()
        except Exception:
            body = response.text
        return response.status_code, body
    except requests.exceptions.RequestException as e:
        return None, f"Hermes request failed: {e}"


def find_child_concept(hermes_data: Dict[str, Any]) -> tuple:
    if isinstance(hermes_data, str):
        return None, None

    if not isinstance(hermes_data, dict):
        return None, None

    candidates = []

    for key in ["directChildren", "children", "concepts", "items", "results", "members"]:
        value = hermes_data.get(key)
        if isinstance(value, list):
            candidates.extend(value)

    for item in candidates:
        if isinstance(item, dict):
            child_id = item.get("conceptId") or item.get("id") or item.get("code")
            child_term = item.get("preferredTerm") or item.get("term") or item.get("display") or item.get("fsn")
            if child_id and child_term:
                return child_id, child_term

    parent_relationships = hermes_data.get("parentRelationships", [])
    if isinstance(parent_relationships, list):
        for relationship in parent_relationships:
            if isinstance(relationship, dict) and relationship.get("typeId") == "116680003":
                child_id = relationship.get("sourceId")
                child_term = relationship.get("sourceTerm")
                if child_id and child_term:
                    return child_id, child_term

    return None, None


def build_target_condition(patient_id: str, condition_text: str) -> Dict[str, Any]:
    return {
        "resourceType": "Condition",
        "meta": {
            "profile": [US_CORE_CONDITION_PROFILE]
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
        "code": {
            "text": condition_text
        },
        "subject": {
            "reference": f"Patient/{patient_id}"
        }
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

    # Step 1: Accessing patient from Task 1 - Emma Smith
    patient_id = "9d0432ce-07ad-42c4-953b-e448fd17d685"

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

    # Step 4: Getting the full condition resource to extract SNOMED concept ID
    print("Step 4: Retrieving full condition resource")
    one_condition_result = get_condition(OPENEMR_BASE_URL, essential["id"])
    print(f"Single condition retrieval status: {one_condition_result[0]}")
    print()

    concept_id = None
    if one_condition_result[0] == 200:
        one_condition = one_condition_result[1]

        # Extracting SNOMED concept ID from coding
        for coding in one_condition.get("code", {}).get("coding", []):
            if coding.get("system") == "http://snomed.info/sct":
                concept_id = coding.get("code")
                print(f"SNOMED Concept ID: {concept_id}")
                print(f"SNOMED Display: {coding.get('display', 'N/A')}")
                break

    if not concept_id:
        concept_id = "59621000"
        print(f"Using fallback SNOMED Concept ID: {concept_id}")

    print()

    # Step 5: Finding a child term using Hermes
    print("Step 5: Querying Hermes for extended SNOMED information")
    hermes_result = get_snomed_extended(HERMES_BASE_URL, concept_id)
    print(f"Hermes query status: {hermes_result[0]}")

    if hermes_result[0] != 200:
        print("Failed to retrieve SNOMED information from Hermes. Exiting.")
        exit(1)

    hermes_data = hermes_result[1]
    print(f"Parent concept: {hermes_data.get('preferredTerm', 'N/A')}")
    print()

    print("Step 6: Finding a child concept")
    child_id, child_term = find_child_concept(hermes_data)

    if not child_id or not child_term:
        print("No child concept found. Using a known child term as demonstration.")
        child_id = "1201005"
        child_term = "Benign essential hypertension"

    print(f"Child Concept ID: {child_id}")
    print(f"Child Concept Term: {child_term}")
    print()

    # Step 7: Getting the patient ID from Primary Care server
    primary_care_patient_id = "REPLACE_WITH_PATIENT_ID_FROM_TASK1"

    print("Step 7: Creating Condition on Primary Care EHR server")
    print(f"Using Patient ID from Task 1: {primary_care_patient_id}")

    if primary_care_patient_id == "REPLACE_WITH_PATIENT_ID_FROM_TASK1":
        print()
        print("WARNING: Please update primary_care_patient_id with the actual patient ID")
        print("         created in Task 1 before running this step.")
        print()
        print("To complete this task:")
        print("1. Run Task 1 and note the created Patient ID")
        print("2. Update the primary_care_patient_id variable in this script")
        print("3. Re-run this script")
        print()
    else:
        target_condition = build_target_condition(primary_care_patient_id, child_term)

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
                print(f"✓ Successfully created Condition with ID: {created_condition_id}")
            else:
                print("✓ Condition created successfully")
        else:
            print("✗ Failed to create Condition")

    print()
    print("TASK 2 - CHILD COMPLETED")
    print()
    print(f"  {US_CORE_CONDITION_PROFILE}")